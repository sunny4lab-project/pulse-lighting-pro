# 110-minute rehearsal on 1514719: passed

24 December 2026, Church Mac mini, from source. Simulated service: mock USB and network loopback only, no light output.
Command: `verify_service_rehearsal.py --minutes 110 --fixtures 32 --fault-every 15`.

| | |
|---|---|
| Frames | 164,681 at 25.0 a second |
| Late, dropped | 0, 0 (also 0 around the faults) |
| Longest interval | 43.3 ms (limit 60; previous qualified version 54.7) |
| USB unplugged and replugged | 7 of 7: blackout held, output waited, then returned. The 14 write errors are these |
| Blackout checks | 163, 0 failures |
| Operator actions | 818 GO, 328 looks, 163 blackouts, 109 saves and more; 0 errors |
| Longest window pause | 98.5 ms |
| Memory | 262.5 to 295.5 MB, level from minute 33 (294.7) |
| Widgets | 3,106 at start and end |
