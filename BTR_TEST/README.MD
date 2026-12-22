Alarm Clock CLI

A local Python alarm clock. No third-party packages, web UI, React, or database.

Requirements
    Python 3.10+



A terminal session kept open while alarms are running

    Run

    python alarm_clock.py

Interactive commands:

    add 07:30 Wake up
    add 08:00 Standup --days mon,tue,wed,thu,fri
    list
    remove <ID>
    disable <ID>
    enable <ID>
    snooze
    dismiss
    help
    quit

You can also use one-shot commands:

    python alarm_clock.py add 07:30 Wake up
    python alarm_clock.py list
    python alarm_clock.py remove <ID>

Alarms are stored in ~/.alarm_clock.json by default. Override this with --file ./alarms.json.
Set the snooze duration with --snooze 10.
Notes / limitations


Keep the process running; this is not an operating-system background service.

Audible alerts use the terminal bell (BEL), which depends on terminal settings. The text alert is always printed.

Times use the computer's local timezone and 24-hour format.
Recurring days are available in interactive mode via --days mon,tue,wed,thu,fri,sat,sun.

Snooze and dismiss are interactive-session controls.