# VRChat web API, pipeline and VRChat's own files

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

Read this before any work that calls the VRChat web API, opens the pipeline websocket, asks for or keeps a VRChat login, adds a `vrchatapi` SDK, or reads a file VRChat writes (logs, `config.json`, camera paths, OSC configs). OSC and OSCQuery stay in `platform-osc-and-ranks.md`; terms, guidelines and the brand in `rules-terms-and-brand.md`.

Gathered 2026-12-24 from: the Creator Guidelines section "API Usage / Bots" (VRChat's only statement on the API), Terms of Service 13.2, vrchat.community (FAQ, Websocket API, Instances), the spec repo `vrchatapi/specification` on GitHub (API 1.22.0, OpenAPI 3.2.1, last commit 2026-12-20), `vrchatapi-rust` (crate 1.24.1-nightly.4, 2026-12-20), `vrchatapi-javascript` (2026-10-08), docs.vrchat.com (Local VRChat Storage, Configuration File, Launch Options, Two-Factor Authentication) and a real camera path export.

## What VRChat allows (Creator Guidelines, "API Usage / Bots")

- The API is undocumented and unsupported. Endpoints can change or vanish without notice. VRChat calls vrchat.community unofficial but "tends to be accurate", and talks to that team about breaking changes.
- Apps may use the API on these conditions:
 1. Nothing malicious or disruptive. VRChat moderates the app's author **and every user of the app**.
 2. Never upload worlds, avatars or similar assets for a user, from a server or from the user's PC.
 3. **Never ask for or store anyone's VRChat credentials: username, password, login or auth tokens, or session data.** VRChat says it has no OAuth and asks apps to "do your best" anyway.
 4. No repeated, unmetered requests. Cache what rarely changes. Handle HTTP codes. On a 429, back off.
 5. Never schedule calls on fixed clock marks (top of the minute). Add a random offset or count from the app's start.
 6. Send `User-Agent: <applicationName>/<version> <contact>` (VRChat's example: `VRCAPIApp/1.5.1 contact@example.com`). A missing or false one gets moderated.
 7. Never act for another user. VRChat assumes every call comes from that user's own device and IP.
 8. VRChat gives no support for apps it did not make.
- Terms 13.2 (i) and (j) also ban use "inconsistent with individual human usage" and any automated means "not provided by us" to access or extract data, and (m) bans non-public areas. The guidelines above are how far VRChat tolerates apps inside that ban.
- Older staff statement (Tupper, quoted in the `vrchatapi-rust` README): at most one query every 60 seconds, abuse can end the account, endpoints can break at any time. Treat it as the ceiling for any background call.
- vrchat.community FAQ: rate limits come at any time and are not predictable. Exponential backoff (1 s, 2 s, 4 s...) is required, not optional.

## Auth flows (spec)

- Base URL `https://api.vrchat.cloud/api/1`. Schemes: the `auth` cookie; HTTP Basic on `GET /auth/user` with `base64(urlencode(username):urlencode(password))`; the `twoFactorAuth` cookie (remembers a 2FA device).
- Every Basic login opens a new session, and sessions per account are limited. Reuse the `auth` cookie; the SDKs keep cookies only while the program runs.
- 2FA: authenticator code (`verify2FA`), email code (`verify2FAEmailCode`), recovery code (`verifyRecoveryCode`; 10 codes, each used once). Steam, Meta and Viveport logins use their own 2FA.
- Device code flow (behind the client's QR login since 2026.4.1): `POST /auth/device/code` makes a code, a logged-in user approves it with `POST /auth/device/approve`, and the device polls `POST /auth/device/status` (no login needed), which sets the `auth` cookie once approved. The password never reaches the app, but the app still ends up holding an auth cookie, which the guideline counts as session data.
- `getSsoToken` (a token for a third-party service) and `getOAuthRedirectCode` exist. VRChat documents neither for apps.

## Calls that need no login (`security: []` in the spec)

`getConfig` (`/config`, which holds the world URL allowlists), `getHealth`, `getSystemTime`, `getCurrentOnlineUsers`, `getWorld`, `getWorldMetadata`, `getCSS`, `getJavaScript`, `getBeta`, and the account recovery calls (`confirmEmail`, `resetPassword`, `verifyLoginPlace`, `checkDeviceCode`). A world's name, author and image from a `wrld_` id need no login.

## Areas (operations per spec file, 2026-12-20; 355 in total)

authentication 33, avatars 14 (search, select, fallback, impostor queue), calendar 13, economy 49, favorites 10, files 19, friends 6 (includes `boop`), groups 57, instances 14, inventory 18, invite 11, jams 5, miscellaneous 17, notifications 13 (v1 and v2), playermoderation 5, prints 5, props 8, users 38, worlds 20. Every release publishes the spec as OpenAPI 3.2, 3.1 and 3.0 (`info.x-links`). Some values are marked `Unknown`, and the live API can disagree with the spec.

## Pipeline websocket (vrchat.community "Websocket API")

- `wss://pipeline.vrchat.cloud/?authToken=<auth cookie>`, with a proper User-Agent. Receive only; sending is undefined behaviour.
- Several connections at once all get the same messages.
- `content` is a JSON string inside the JSON (decode twice), except `see-notification` and `hide-notification`, which carry a notification id.
- On a bad state the server sends `{"err": "..."}` and closes. A token used from another IP than the one that logged in is refused ("authToken doesn't correspond with an active session").
- Events: `notification`, `response-notification`, `see-notification`, `hide-notification`, `clear-notification`, the NotificationV2 set, `friend-add`, `friend-delete`, `friend-online`, `friend-active`, `friend-offline`, `friend-update`, `friend-location`, `user-update`, `user-location`, `user-badge-assigned`, `user-badge-unassigned`, `content-refresh`, `modified-image-update`, `instance-queue-joined`, `instance-queue-ready`, `group-joined`, `group-left`, `group-member-updated`, `group-role-updated`. Check the page for the full list and shapes before you rely on one.

## Instances and locations (vrchat.community "Instances")

- A location is `wrld_<id>:<instanceId>`. Instance id parts: none for Public; `~hidden(<usr>)` Friends+; `~friends(<usr>)` Friends; `~private(<usr>)~canRequestInvite` Invite+; `~private(<usr>)` Invite; `~group(<grp>)~groupAccessType(public|plus|members)`; `~ageGate` (18+ verified only); `~region(us|use|eu|jp)` (default `us`); `~nonce(<key>)` locks a non-public instance.
- Special values: `""` (none), `"offline"` (client not running and no pipeline), `"traveling"` (between instances).
- The Owner made the instance (permanent, can kick without a vote). The Instance Master is whoever has been there longest (the Photon sync master).

## SDKs

- Generated from the spec: Rust (`vrchatapi` crate: reqwest 0.13, `native-tls` by default, `rustls` feature), JavaScript and TypeScript (`vrchat`, with a pipeline client), Python,.NET, Dart, Java. The spec project asks apps to use an SDK rather than raw calls, and to report spec errors upstream instead of patching locally.

## VRChat's own files (docs.vrchat.com)

Root: `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\`.

- `output_log_yyyy-MM-dd_HH-mm-ss.txt`: the app log (Udon output too, and the OSC port lines). VRChat deletes logs 24 hours or older when it starts.
- `config.json` (PC only; VRChat never creates it): `disableRichPresence`; `cache_directory`; `cache_size` (GB, at least 30); `cache_expiry_delay` (days, at least 30); `camera_res_width` and `camera_res_height` (1280-7680 by 720-4320, used when the camera's resolution is set to Config); `screenshot_res_width` and `screenshot_res_height` (1280-3840 by 720-2160, F12); `picture_output_folder`; `picture_output_split_by_date` (default true, one `YYYY-MM` folder a month); `camera_spout_res_width` and `camera_spout_res_height` (720p to 4K); `fpv_steadycam_fov` (30-110, vertical); the particle limiter keys (`ps_*` with `"betas": ["particle_system_limiter"]`). Paths use `/` or `\\`.
- Folders: `Cache-WindowsPlayer\` (downloads), `Avatars\` (Build & Test avatars), `OSC\` (per-avatar OSC configs, see `platform-osc-and-ranks.md`), `LocalAvatarData\` (saved parameters of worn avatars), `Tools\` (video URL parser). `LocalPlayerModerations`: Show and Hide Avatar choices, one line each, `<key padded with spaces to 64><3-digit value>\r\n`, `004` hide, `005` show.
- Elsewhere: `%TEMP%\VRChat\VRChat` (analytics), registry `HKCU\Software\VRChat\vrchat` (Unity PlayerPrefs), photos in `Pictures\VRChat\YYYY-MM\`.
- Camera paths: `Documents\VRChat\CameraPaths\VRChat_CameraPath_<World|Local>_YYYY-MM-DD_HH-MM-SS.json`. A JSON array of points, each `IsLocal` (bool), `Position {X, Y, Z}`, `Rotation {X, Y, Z}` (euler degrees), `FocalDistance`, `Aperture`, `Hue`, `Saturation`, `Lightness`, `LookAtMeXOffset`, `LookAtMeYOffset`, `Zoom`, `Exposure`, `Speed`, `Duration`, `Index` (order), `PathIndex` (which path, for multi stream). A Local export stores positions and yaw relative to the player. The user's two exports (2026-01-17, six points each): Hue 120, Saturation 100, Lightness 50, Zoom 45, Aperture 15, FocalDistance 2, Speed 3, Duration 2, Exposure 0. `/dolly/Import` takes this text.

## Launch options

`--osc=inPort:outIP:outPort`, `--no-vr`, `--profile=N` (another local profile, 0 is the default), `--fps=N`, `--midi=<device name part>`, `--watch-worlds`, `--watch-avatars`, `--enable-sdk-log-levels`, `--enable-udon-debug-logging`, `--enable-verbose-logging`, `--skip-registry-install`, `--ignore-trackers=<serial>,<serial>` (`%20` for a space), `--enable-hw-video-decoding` and `--disable-hw-video-decoding`, `--enable-amd-stutter-workaround` (renamed from the disable form in 2026.1.2; off by default), `--affinity=<hex mask>`, `--process-priority=-2..2`, `--main-thread-priority=-2..2`, `--enforce-world-server-checks`, `--error-world`; Unity's `-screen-width`, `-screen-height`, `-screen-fullscreen`, `-monitor`. Quest takes none of them. `--enable-debug-gui` is not needed since 2025.4.2 (always on).
