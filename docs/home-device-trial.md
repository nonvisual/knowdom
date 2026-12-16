# Supervised Android practice on home Wi‑Fi

This is the opt-in [#108](https://github.com/nonvisual/knowdom/issues/108) trial
approved in [DEC-I108](decisions/DEC-I108-home-device-trial.md). Use one
designated Android phone running Chrome and a parent on the Mac, together
in one sitting. The parent does setup, verifies the boundary, supervises the
mission, and wipes the trial afterward. Use the pinned synthetic worksheet
and no identifying details. The child's answers and timings stay in the
disposable local database, to review on the Mac only. Do not record the trial.

## Start from the Mac

1. Install the [normal local dependencies](../README.md) first, including locked
   frontend dependencies, `uv`, Node, `openssl`, and Docker Engine 28+ on a local Unix
   socket. Have `postgres:17` in the local Docker image cache (`docker pull
   postgres:17` during setup if needed). The trial itself never pulls a Docker
   image or uses cloud inference, external mail, public DNS or a paid service.
2. Connect both devices to the same **private home Wi‑Fi**. In macOS
   **System Settings → Wi‑Fi → Details → TCP/IP**, read the Mac's private IPv4
   address. Keep the Mac awake, on power and with the lid open, for example by
   running `caffeinate -i` in a separate terminal for this sitting only.
3. From the repository root in an interactive terminal (not a logged or shared
   terminal), start:

   ```sh
   uv run --locked knowdom home-trial start --host <MAC_WIFI_IPV4>
   ```

4. The command prints a loopback **Mac parent** URL, a synthetic sign-in, and
   an **Android child** URL ending in `/kid`. It also prints the locations of
   the two files to transfer, a one-run import password, and a recovery
   command. Keep those details private. Don't pass them to logging software,
   screenshots, chat, shell history, shared drives or a password manager.
   The command builds separate browser bundles, serves no Vite or direct API
   listener, and uses an isolated RAM-backed Postgres container. Worksheet
   extraction uses the pinned fake and the worker's local notification inbox;
   progress summaries use deterministic templates.

### Trust the Mac and authorize only this phone

1. Use a disposable Android user/profile where supported; keep Chrome signed
   out with sync off. Use a guest browser profile on the Mac. Do not proceed
   if you cannot isolate and remove the browser data and credentials.
2. Transfer **only** `knowdom-server-ca.crt` and `knowdom-one-phone.p12`
   directly to the designated phone (for example via a local USB-C drive).
   Don't send either file via cloud or a network share. The `.p12` holds the
   private device key: anyone with the bundle and its password could act as
   the designated phone. Never install it on a second device. The trial
   generates one client identity and discards both signing keys before sharing.
3. On Android, open **Settings → Security & privacy → More security settings
   → Encryption & credentials → Install a certificate** (names vary). Install
   the `.crt` as a **CA certificate** for trusting the Mac. Install the `.p12`
   separately as a **VPN and app user certificate**, using the printed
   password. Note the two trial credential names privately for removal.
4. In Chrome on the phone, open the exact printed HTTPS URL. Select the Knowdom
   trial identity if Chrome asks. You must see the pairing screen **without**
   a certificate warning. Never bypass a warning or weaken trust settings.
   If the phone cannot use the identity, stop, remove the trial credentials,
   and report this device/version as not verified.
5. Before involving the child, verify on a separate Wi‑Fi client without the
   `.p12` that the child URL returns **no HTTP response**, even when trusting
   the server CA for just that request. For example, on a client with `curl`,
   temporarily copy **only the public** `.crt` and use:
   `curl --noproxy '*' --cacert <SERVER_CA_FILE> --max-time 5 <CHILD_URL>`.
   A TLS client certificate alert or handshake close with no HTTP response is
   a pass if the authorized phone simultaneously reaches the page. A plain
   certificate-trust error, network timeout or ordinary HTTP rejection isn't proof.
   Delete that public CA copy; don't install it into the other client's trust
   store. At the Mac Wi‑Fi address, neither the parent's port nor the database
   port should accept a TCP connection. They are the first and third entries
   in `listen-ports`, beside the two trust files on the Mac.
   With the real phone identity, `GET /`, `GET /docs` and requests to parent
   API routes on the child origin remain blocked. Return to `/kid`.

The child listener is bound only to the selected IPv4 address. It authenticates
the phone before serving the child page or its assets. Only the exact child
operations reach in-process FastAPI: session, pair, unlock, lock,
practice state, treasury, start, progress, submit and report. Nothing changes
the app's host-only `Secure`, `HttpOnly`, `SameSite=Strict` cookies. Keep the
Wi‑Fi private; this is not public hosting or a way to share the parent app.

## Run and repeat

- On the Mac, sign in, create the disposable profile with synthetic consent,
  and set a new PIN under **Settings → Set up a tablet**. In **Worksheets**,
  choose the [pinned synthetic PNG](fixtures/m1-a4-single-error/worksheet.png),
  approve the preview, wait for the local extraction, and confirm the worksheet.
  Keep the Mac tab available for reviewing the result.
- On the phone, pair once with a fresh code. While locked, select **Use a new
  pairing code** to try the same code again and confirm it is rejected. Return to
  the profile chooser; the existing pairing should still work. Alternatively,
  wait out a code's 10-minute expiry before testing its rejection, then issue
  a fresh code to pair. Don't erase Chrome site data during the run.
- Unlock by PIN. Start the mission by touch, reload mid-mission, and verify
  the same mission resumes. Close and reopen Chrome and check again. Lock
  explicitly, then unlock by PIN without re-pairing. Complete the mission and
  verify the result in the parent worksheet/progress view on the Mac.
- Repeat another sitting only after completing cleanup. Start again for a
  fresh database, origin, parent, PIN, pairing and phone identity.

### Stop and verify cleanup

1. Press **Ctrl+C** in the start terminal. Sharing also ends automatically after
   two hours. Wait for confirmation that the sockets are closed and the trial
   database and Mac trial files have been removed. This never touches the
   regular dev database. If cleanup is interrupted or cannot verify removal,
   bring the same local Docker engine/Wi‑Fi back and run the printed recovery
   command from an interactive shell with the same user and temp environment:

   ```sh
   uv run --locked knowdom home-trial cleanup <PRINTED_RUN_ID>
   ```

   If the start process still holds the trial open, stop it before retrying.
   Reverting any repository change is **not** needed to turn access off.
2. On the phone, try a fresh reload of the URL; it must not connect. In Chrome
   delete the trial site's data (including its cookies) and close its tabs.
   In Android **Encryption & credentials**, remove the Knowdom user CA and
   the Knowdom client credential individually. Do not clear other credentials.
   Verify both entries are gone. Delete the two transferred files from the
   phone, the transfer medium and any temporary copies, including trash. Remove
   the temporary Android user/profile if used, and discard the Mac's guest browser
   profile. Clear the private terminal scrollback and any pairing clipboard entry.
   Stop `caffeinate` if you started it.
3. Keep only a redacted checklist with device model, Android and Chrome versions
   and pass/fail for: trusted child page; other Wi‑Fi client denied; parent
   routes and private ports blocked; worksheet confirmed; stale code rejected; pairing
   and unlock; reload/reopen; lock/unlock; touch completion; Mac result; stopped
   URL; database/files/site data/credentials removed. No child data, photos,
   screenshots, recordings, answer values, timings, IPs, codes or credentials.

If the phone cannot connect, check the exact address and port, Wi‑Fi network,
Mac sleep state, and whether the network isolates clients. Don't change router
settings or make persistent firewall exceptions. If the Mac's Wi‑Fi address
changes, stop and clean up before restarting with a new address and trust
material. If the Mac firewall or client isolation blocks the trial, use its
failure as evidence and stop; don't widen the bind or share another service.
