# Compatibility register

No gameplay or anti-cheat assurance. Use only operator-controlled targets until policy and compatibility review. Testing the standalone harness never advances a game automatically.

| Title | Status | Policy and test gate |
|---|---|---|
| Fortnite | Not tested | [Epic rules](https://www.epicgames.com/site/en-US/community-rules). Review current terms and obtain authorization before testing. |
| Valorant | Not tested | [Riot terms](https://www.riotgames.com/en/terms-of-service) specifically restrict unauthorized interception or redirection. Do not use capture. Desktop rejects Valorant paths. |
| Counter-Strike 2 | Not tested | [Valve VAC](https://help.steampowered.com/en/faqs/view/571A-97DA-70E9-FF74). Require approval and private test conditions. |
| Apex Legends | Not tested | [EA user agreement](https://www.ea.com/legal/user-agreement). Check third-party program rules and publisher authorization. |
| Rocket League | Not tested | [Code of conduct](https://www.rocketleague.com/en/code-of-conduct). Check current terms and obtain permission. |
| Call of Duty | Not tested | [Activision enforcement](https://support.activision.com/articles/call-of-duty-security-and-enforcement-policy). Review unauthorized software policy before testing. |

## Evidence requirements

1. **Not tested** is the default. Record permission, title version, OS, launcher, child image, region, transport and endpoint provenance. Do not assume ports or server ranges.
2. **Controlled networking tests passed** requires an authorized profile-specific fixture with independent destination logs, a negative process control, return traffic and clean disable.
3. **Game connection verified** requires an authorized live connection with matching relay and destination evidence and healthy direct control. Installation alone is insufficient.
4. **Gameplay verified** requires repeated authorized sessions, game-appropriate telemetry, reconnect, disable and rollback on supported OS versions. Retain aggregated measurements only.
5. **Known compatibility issue** supersedes successful stages on a reproducible failure. Stop on a publisher warning, anti-cheat rejection or policy conflict. Never disable security features or attempt to evade checks.

Record each result with date, build hash, operator authorization, measurements, reason for status transition and signed-off reviewer. No injection, memory manipulation, file edits or payload capture. Exclude shared launcher services and unrelated child processes.

## Offline evidence review

All six titles remain **Not tested**. Check the publisher links and holds in [the catalog](compatibility/catalog.json) again before each session. Valorant is on hold. Passing a driver test grants no game permission.

Generate a private checklist with `python3 compatibility/review.py --template 1 > record.json`. Use 2 for connection and 3 for gameplay. Record the exact commit, OS and game builds, protocol, permission reference, reviewer and SHA-256 of separately retained evidence. Run `python3 compatibility/review.py record.json`. This checks structure and promotion requirements only. A reviewer must verify the artifacts and authorization independently. Keep private records outside source control. Stop on any protection warning and mark blocked.
