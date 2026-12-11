# Motor controller: temperature guard

- Read the temperature sensor every 1 ms.
- Wake-up latency must stay under 100 us.
- Jitter must be no more than 50 us.
- Each cycle must complete within 500 us of its release.
- Stop the motor within 5 ms of an over-temperature fault.
- Never miss more than one sample in a row.
- Must be reviewed by the safety engineer.
