# MK Route | private candidate release notes

These are engineering changes for invited testing. Match the revision to its build and test evidence before distributing. No public service, game compatibility or price is announced.

## What to exercise

- Compare the configured direct and relayed echo routes. These samples describe a test endpoint. They cannot establish the latency of a game.
- Arm a specific executable for new connections to the approved endpoint. Test TCP and UDP separately and verify an unrelated process stays direct.
- Use adaptive UDP on two ingress paths sharing one egress. Check the observed egress address, interruption duration, duplicate deliveries and switch count. Reconnect if the exit changes.
- In a build with the approved authentication origin, test code activation, remembered sessions, sign-out, expiry, revocation and device binding on a private test account. Verify relay enforcement separately.
- Review [operating assumptions](../ops/README.md), including the cost worksheet, pressure-based discovery withdrawal and private deployment restrictions.

## Limitations

The helper is separate from the desktop package. A driver signature does not authenticate the application. Use the verified private build on disposable Windows systems. There is one authorized destination per activation. Dynamic game server discovery, protected game compatibility, physical-network performance, third-party hosting and production credentials require separate acceptance. The operator must verify updater trust, restoration, signing, authorization and realistic capacity before a public launch.

See the [support guide](SUPPORT.md) for incident and removal steps. Contact the organizer before any live game or external server trial.
