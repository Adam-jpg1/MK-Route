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
| Overwatch 2 | Not tested | [Publisher](https://www.blizzard.com/en-us/legal). Review Blizzard's EULA and anti-cheat rules. Separate Battle.net traffic from the game. |
| League of Legends | Not tested | [Publisher](https://www.riotgames.com/en/terms-of-service). Riot restricts unauthorized interception and redirection. Do not enable capture. |
| Rainbow Six Siege | Not tested | [Publisher](https://www.ubisoft.com/legal/documents/termsofuse/en-US). Review Ubisoft terms and Siege-specific anti-cheat guidance. Exclude Ubisoft Connect services. |
| PUBG | Not tested | [Publisher](https://pubg.com/en/clause/rules_of_conduct). Confirm regional rules of conduct and permission for third-party networking software. |
| Marvel Rivals | Not tested | [Publisher](https://www.marvelrivals.com/). Locate the current regional user agreement from the publisher and verify third-party tool rules. |
| Roblox | Not tested | [Publisher](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use). Review Roblox terms and the individual experience rules. Exclude Studio and browser traffic. |
| Minecraft | Not tested | [Publisher](https://www.minecraft.net/en-us/eula). Review the EULA and server rules. Test Java and Bedrock separately. Never select a shared Java runtime. |
| Escape from Tarkov | Not tested | [Publisher](https://www.escapefromtarkov.com/legals/license_agreement). Verify the license for the tested build and BattlEye requirements. Exclude the launcher. |
| Battlefield | Not tested | [Publisher](https://www.ea.com/legal/user-agreement). Review EA rules for the specific Battlefield release. Do not transfer results across releases. |
| GTA Online | Not tested | [Publisher](https://www.rockstargames.com/legal). Review Rockstar terms and online enforcement rules. Separate Legacy and Enhanced builds. |

## Evidence requirements

1. **Not tested** is the default. Record permission, title version, OS, launcher, child image, region, transport and endpoint provenance. Do not assume ports or server ranges.
2. **Application detected** requires independent verification of the game image and publisher, excluding launcher and shared services. No packets are sent and no networking approval is implied.
3. **Controlled network tests passed** requires an authorized profile-specific fixture with independent destination logs, a negative process control, return traffic and clean disable.
4. **Game connection verified** requires an authorized live connection with matching relay and destination evidence and healthy direct control. Installation alone is insufficient.
5. **Gameplay verified** requires repeated authorized sessions, game-appropriate telemetry, reconnect, disable and rollback on supported OS versions. Retain aggregated measurements only.
6. **Known compatibility issue** supersedes successful stages on a reproducible failure. Stop on a publisher warning, anti-cheat rejection or policy conflict. Never disable security features or attempt to evade checks.

Record each result with date, build hash, operator authorization, measurements, reason for status transition and signed-off reviewer. No injection, memory manipulation, file edits or payload capture. Exclude shared launcher services and unrelated child processes.

## Offline evidence review

All 16 titles remain **Not tested**. Check the publisher links and holds in [the catalog](compatibility/catalog.json) again before each session. Valorant and League of Legends are on hold under Riot's terms. The other nine additions are also on hold pending title-specific review. The first six titles are the priority group. A hold blocks networking and gameplay promotion in the offline reviewer. It does not enforce a runtime executable ban. The links are review starting points, including the publisher homepage for Marvel Rivals. Verify the current regional agreements and authorization independently. Passing a driver test grants no game permission.

Generate a private checklist with `python3 compatibility/review.py --template 1 > ~/record.json`. Use 0 for detection-only evidence, 1 for controlled networking, 2 for connection and 3 for gameplay. Keep protocol set to none and sessions at zero for detection. Record the exact commit, OS and game builds, protocol, permission reference, reviewer and SHA-256 of separately retained evidence. Run `python3 compatibility/review.py ~/record.json`. This checks structure and promotion requirements only. A reviewer must verify the artifacts and authorization independently. Keep private records outside source control. Stop on any protection warning and mark blocked.

## Physical Windows acceptance for a future trial

No personal PC or live game is needed for hosted checks. Keep one evidence bundle per hardware, OS, driver and application build. Use disposable Windows 10 x64 and Windows 11 x64 machines with the normal security configuration. Keep Secure Boot, memory integrity, firewall, antivirus and game protections unchanged. Stop on a security warning.

1. Record OS build, test machine class, adapter type, driver version, installer hash and commit. Verify artifact provenance. Follow [the controlled validation procedure](BETA.md#verify-on-windows-x64) in a private folder. Close games and other capture tools first.
2. Before installation verify ordinary direct connectivity and record the local DNS, default routes, adapter and WinDivert service state privately. Run **Validate.cmd** and approve only the expected elevation. Require a fresh timestamp and final PASS in validation.log. Confirm both IPv4 and IPv6, TCP and UDP, relay counters, direct control, MTU rejection, repeated activation, failure and cleanup. A blocked driver leaves the run incomplete.
3. Test the installer and portable UI separately using [the desktop trial](BETA.md#desktop-capture-trial). Confirm child selection, direct connectivity for another executable, transparent forwarding only to the approved endpoint and return of the random challenge. Export diagnostics and inspect for personal data. Do not publish local addresses, paths or credentials.
4. While sending controlled traffic, test relay interruption, abrupt desktop exit, sleep and resume, Wi-Fi disconnect and Ethernet handoff separately. Measure interruption duration and check unselected connectivity. Explicitly reconnect if the source address changes. Record any session loss.
5. Disable, remove the optional helper and uninstall the UI. Reboot and repeat the baseline checks. Verify the helper has exited and no unexpected DNS, routes or persistent service changes remain. Do not remove a shared driver used by another application. Repeat installation and removal. Exercise interrupted install and uninstall only on a recoverable test image.
6. A reviewer must reconcile client, relay and authorized destination counters, confirm restoration and review warnings before accepting hardware results. Record VM, physical fixture and live gameplay evidence separately. Any missing evidence leaves the corresponding check open.

## Source review limits

The 16 linked publisher pages were reachable during this source review. Epic's community rules and EA's user agreement prohibit cheating. Activision describes RICOCHET checks, Valve identifies VAC, and the Rocket League code of conduct requires Easy Anti-Cheat for online PC play. Riot restricts unauthorized interception and redirection. Ubisoft's competitive integrity terms refer specifically to intercepting traffic with packet sniffing. Keep those titles on hold pending explicit approval. These rules do not establish any publisher's acceptance of this tool.

Some destinations return legal indexes or application shells. In particular, the Marvel Rivals homepage, Blizzard and Rockstar legal indexes and the Tarkov page did not establish title-specific authorization. Recheck the current regional text and exact edition. Public terms never establish which server a particular session uses. Require permission and independently observed destination and protocol evidence for each build. Avoid static IP or port assumptions, shared launcher capture and any use of private match traffic without consent.
