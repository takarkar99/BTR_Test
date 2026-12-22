#!/usr/bin/env python3
"""A small, dependency-free command-line alarm clock."""
from __future__ import annotations
import argparse
import json
import os
import sys
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

DEFAULT_FILE = Path.home() / ".alarm_clock.json"
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass
class Alarm:
    id: str
    time: str
    label: str = "Alarm"
    days: tuple[str, ...] = ()
    enabled: bool = True
    last_fired: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "Alarm":

        return cls(
            id=str(data["id"]), time=str(data["time"]),
            label=str(data.get("label", "Alarm")),
            days=tuple(data.get("days", ())),
            enabled=bool(data.get("enabled", True)),
            last_fired=data.get("last_fired"),
        )

    def next_occurrence(self, now: datetime) -> Optional[datetime]:

        hour, minute = map(int, self.time.split(":"))
        for offset in range(8 if self.days else 1):
            candidate_date = now.date() + timedelta(days=offset)
            if self.days and DAYS[candidate_date.weekday()] not in self.days:
                continue
            candidate = datetime.combine(candidate_date, datetime.min.time()).replace(hour=hour, minute=minute)
            if candidate > now and candidate.isoformat(timespec="minutes") != self.last_fired:
                return candidate
        return None


class AlarmStore:
    def __init__(self, path: Path = DEFAULT_FILE):

        self.path = path
        self.lock = threading.RLock()

    def load(self) -> list[Alarm]:

        with self.lock:
            if not self.path.exists():
                return []
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                return [Alarm.from_dict(item) for item in raw]
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                raise RuntimeError(f"Cannot read alarm file {self.path}: {exc}") from exc

    def save(self, alarms: list[Alarm]) -> None:
        
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(self.path.suffix + ".tmp")
            temp.write_text(json.dumps([asdict(a) for a in alarms], indent=2), encoding="utf-8")
            os.replace(temp, self.path)


class AlarmClock:
    def __init__(self, store: AlarmStore, snooze_minutes: int = 5):

        self.store = store
        self.snooze_minutes = snooze_minutes
        self.stop_event = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.active_lock = threading.Lock()
        self.active_alarm: Optional[Alarm] = None
        self.snooze_until: Optional[datetime] = None
        self.snoozed_label: Optional[str] = None

    def add(self, alarm_time: str, label: str, days: tuple[str, ...] = ()) -> Alarm:

        validate_time(alarm_time)
        normalized_days = tuple(dict.fromkeys(d.lower() for d in days))
        invalid = set(normalized_days) - set(DAYS)
        if invalid:
            raise ValueError(f"Unknown day(s): {', '.join(sorted(invalid))}")
        alarm = Alarm(uuid.uuid4().hex[:8], alarm_time, label.strip() or "Alarm", normalized_days)
        alarms = self.store.load()
        alarms.append(alarm)
        self.store.save(alarms)
        return alarm

    def remove(self, alarm_id: str) -> bool:

        alarms = self.store.load()
        remaining = [a for a in alarms if a.id != alarm_id]
        if len(remaining) == len(alarms):
            return False
        self.store.save(remaining)
        return True

    def set_enabled(self, alarm_id: str, enabled: bool) -> bool:

        alarms = self.store.load()
        for alarm in alarms:
            if alarm.id == alarm_id:
                alarm.enabled = enabled
                self.store.save(alarms)
                return True
        return False

    def list_alarms(self) -> list[Alarm]:

        return sorted(self.store.load(), key=lambda a: (a.time, a.label.lower()))

    def start(self) -> None:

        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, name="alarm-scheduler", daemon=True)
        self.thread.start()

    def stop(self) -> None:

        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=2)

    def dismiss(self) -> None:

        with self.active_lock:
            self.active_alarm = None
            self.snooze_until = None
            self.snoozed_label = None

    def snooze(self) -> bool:

        with self.active_lock:
            if self.active_alarm is None:
                return False
            self.snooze_until = datetime.now() + timedelta(minutes=self.snooze_minutes)
            self.snoozed_label = self.active_alarm.label
            self.active_alarm = None
            return True

    def _run(self) -> None:

        while not self.stop_event.is_set():
            now = datetime.now()
            with self.active_lock:
                if self.snooze_until and now >= self.snooze_until:
                    label = self.snoozed_label or "Alarm"
                    print(f"\n\n⏰ SNOOZE: {label}!", flush=True)
                    self._ring()
                    self.active_alarm = Alarm("snooze", now.strftime("%H:%M"), label)
                    self.snooze_until = None
                    self.snoozed_label = None
            try:
                alarms = self.store.load()
                for alarm in alarms:
                    if not alarm.enabled:
                        continue
                    if alarm.days and DAYS[now.weekday()] not in alarm.days:
                        continue
                    minute_key = now.replace(second=0, microsecond=0).isoformat(timespec="minutes")
                    if now.strftime("%H:%M") == alarm.time and alarm.last_fired != minute_key:
                        alarm.last_fired = minute_key
                        if not alarm.days:
                            alarm.enabled = False  # One-time alarms fire only once.
                        self.store.save(alarms)
                        with self.active_lock:
                            self.active_alarm = alarm
                            self.snooze_until = None
                            self.snoozed_label = None
                        print(f"\n\n⏰ ALARM: {alarm.label} ({alarm.time})", flush=True)
                        self._ring()
            except (OSError, RuntimeError) as exc:
                print(f"\n[Scheduler warning] {exc}", file=sys.stderr, flush=True)
            self.stop_event.wait(1)

    @staticmethod
    def _ring() -> None:
        # BEL works in many terminals; repeated output also makes the event visible.
        for _ in range(3):
            print("\a", end="", flush=True)
            time.sleep(0.15)


def validate_time(value: str) -> None:
    
    try:
        datetime.strptime(value, "%H:%M")
    except ValueError as exc:
        raise ValueError("Time must be in 24-hour HH:MM format (for example, 07:30).") from exc


def format_alarm(alarm: Alarm) -> str:

    repeat = ",".join(alarm.days) if alarm.days else "once"
    status = "on" if alarm.enabled else "off"
    return f"{alarm.id:<8} {alarm.time}  {alarm.label:<24.24} {repeat:<27} {status}"


def interactive(clock: AlarmClock) -> int:

    clock.start()
    print("Alarm Clock — type 'help' for commands, 'quit' to exit.")
    try:
        while True:
            try:
                line = input("alarm> ").strip()
            except EOFError:
                break
            if not line:
                continue
            parts = line.split()
            command, args = parts[0].lower(), parts[1:]
            try:
                if command in ("quit", "exit"):
                    break
                elif command == "help":
                    print("add HH:MM [label words] [--days mon,wed,fri]\nlist\nremove ID\nenable ID\ndisable ID\nsnooze\ndismiss\nhelp\nquit")
                elif command == "list":
                    print("ID       TIME  LABEL                    REPEAT                      STATE")
                    for alarm in clock.list_alarms():
                        print(format_alarm(alarm))
                elif command == "add":
                    if not args:
                        raise ValueError("Usage: add HH:MM [label words] [--days mon,wed,fri]")
                    alarm_time = args[0]
                    days: tuple[str, ...] = ()
                    if "--days" in args:
                        idx = args.index("--days")
                        if idx + 1 >= len(args):
                            raise ValueError("--days needs a comma-separated day list")
                        days = tuple(args[idx + 1].split(","))
                        label = " ".join(args[1:idx]) or "Alarm"
                    else:
                        label = " ".join(args[1:]) or "Alarm"
                    alarm = clock.add(alarm_time, label, days)
                    print(f"Added {alarm.id}: {alarm.time} — {alarm.label}")
                elif command == "remove" and len(args) == 1:
                    print("Removed." if clock.remove(args[0]) else "Alarm not found.")
                elif command in ("enable", "disable") and len(args) == 1:
                    ok = clock.set_enabled(args[0], command == "enable")
                    print("Updated." if ok else "Alarm not found.")
                elif command == "snooze" and not args:
                    print(f"Snoozed for {clock.snooze_minutes} minutes." if clock.snooze() else "No active alarm to snooze.")
                elif command == "dismiss" and not args:
                    clock.dismiss()
                    print("Dismissed.")
                else:
                    print("Unknown command or incorrect arguments. Type 'help'.")
            except (ValueError, RuntimeError) as exc:
                print(f"Error: {exc}")
    except KeyboardInterrupt:
        print("\nStopping alarm clock...")
    finally:
        clock.stop()
    return 0


def main(argv: Optional[list[str]] = None) -> int:

    parser = argparse.ArgumentParser(description="A simple local command-line alarm clock.")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE, help=f"alarm JSON file (default: {DEFAULT_FILE})")
    parser.add_argument("--snooze", type=int, default=5, help="snooze duration in minutes (default: 5)")
    parser.add_argument("command", nargs="?", choices=("add", "list", "remove", "enable", "disable", "run"), default="run")
    parser.add_argument("args", nargs="*")
    ns = parser.parse_args(argv)
    if ns.snooze < 1:
        parser.error("--snooze must be at least 1 minute")
    clock = AlarmClock(AlarmStore(ns.file), ns.snooze)
    try:
        if ns.command == "run":
            return interactive(clock)
        if ns.command == "add":
            if not ns.args:
                parser.error("add requires HH:MM [label words]")
            alarm = clock.add(ns.args[0], " ".join(ns.args[1:]) or "Alarm")
            print(f"Added {alarm.id}: {alarm.time} — {alarm.label}")
        elif ns.command == "list":
            for alarm in clock.list_alarms():
                print(format_alarm(alarm))
        elif ns.command == "remove":
            if len(ns.args) != 1:
                parser.error("remove requires an alarm ID")
            print("Removed." if clock.remove(ns.args[0]) else "Alarm not found.")
        elif ns.command in ("enable", "disable"):
            if len(ns.args) != 1:
                parser.error(f"{ns.command} requires an alarm ID")
            print("Updated." if clock.set_enabled(ns.args[0], ns.command == "enable") else "Alarm not found.")
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
