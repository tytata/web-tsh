# Enrollment workbook web application specification

## Purpose

Provide an authenticated, browser-based way to generate the existing four-sheet
enrollment workbook from a response workbook and a numbered student-photo
folder. Develop and test the application on Windows through localhost first,
then run the same application and SQLite schema in a Linux Docker container.
Preserve the approved workbook behavior in `ENROLLMENT_EXCEL_SPEC.md`.

## Users and access

- Users must sign in with a username and password before uploading files,
  creating a job, or retrieving its result. There is no public registration.
- Store account records in SQLite. Store password hashes, never plaintext
  passwords. The initial account username is `admin`; initialize it only when
  no admin account exists, using an initial password supplied through private
  environment configuration. Never include a usable default password in
  source control or the application image, and never reset an existing
  password automatically on startup.
- Provide a separate password-management script that updates the admin
  password hash in the configured SQLite database. It must prompt for the new
  password interactively rather than accepting it as a command-line argument,
  and must not log the password.
- On Windows development, bind the web server to `127.0.0.1` and allow HTTP
  only for local testing. Do not expose this development mode to the network.
- For Docker deployment, keep SQLite data in a persistent private Docker
  volume, keep the application service private behind Caddy, and serve external
  traffic over HTTPS. Do not use the local-development HTTP setting for a
  public deployment.
- Keep each job's files private and inaccessible to other users or jobs.
- Keep the reusable template library private to the authenticated admin.
- Do not write student values, photo contents, or uploaded filenames containing
  personal data to application logs.
- Delete uploaded files, generated workbooks, and job state no later than
  24 hours after upload. A user may delete a job earlier. Reusable library
  templates are excluded from this job expiry and remain until the admin
  explicitly deletes them.
- Protect login sessions and password authentication against CSRF, session
  theft, and repeated password guessing. Use secure session-cookie settings for
  HTTPS deployment; permit non-Secure cookies only for loopback development.

## User flow and interface

1. The user opens the application and signs in with the initialized admin
   account.
2. The admin can upload a four-sheet `.xlsx` template to the reusable template
   library. The application validates it and displays the saved template in a
   list with its filename, size, and upload time. The admin can select a
   template for a job or delete a saved template.
3. For each job, the user selects one saved template from the library and
   uploads one response `.xlsx` file using file pickers. The user does not need
   to upload the template again.
4. The user selects the numbered photo folder where supported by the browser.
   Offer a `.zip` upload fallback for browsers that do not support folder
   selection. Validate archive entries before processing; never extract files
   outside the job's private temporary directory.
5. The application validates the selected template and inputs and shows a
   privacy-conscious summary: response filename, parsed course identifier,
   number of non-empty response rows, number of usable images, and warnings for
   unmatched or ambiguous photo numbers. Do not display a roster or student
   field values.
6. The user starts generation. Show validation, processing, and completion
   states. Disable duplicate submissions while a job is running. On failure,
   show an actionable error without exposing server paths or sensitive data.
7. On success, show the output filename and offer a **Save to folder** action.
   Use the browser's local directory/file-writing capability only after an
   explicit user action and permission. This requires a secure browser context
   and is not supported consistently across browsers; always offer a normal
   download fallback.
8. The result remains available only until the job's 24-hour expiry or earlier
   user deletion.

The interface must work on desktop and mobile layouts. The primary screen
should keep the input, validation summary, generate action, progress, and result
states clear and sequential.

## File and workbook behavior

- The admin uploads a four-sheet `.xlsx` template to the reusable template
  library once. Validate that it is a supported workbook before adding it to
  the library. The app must not require a template to be configured or present
  on the server at startup.
- Store reusable template workbooks as files in a private `templates`
  subdirectory under `STORAGE_ROOT`; store their generated ID, safe display
  filename, size, and upload timestamp in SQLite. Do not store workbook bytes
  as SQLite BLOBs.
- Keep library templates across application restarts until the admin explicitly
  deletes them. Enforce a 500 MB aggregate library storage limit. If an upload
  would exceed the limit, reject it with a clear error and leave existing
  templates unchanged.
- Only authenticated admin requests may list, upload, select, or delete library
  templates. Validate uploads as `.xlsx` workbooks containing exactly four
  worksheets before adding them to the library. Use server-generated IDs and
  safe filenames for storage; do not use client filenames as filesystem paths.
- When a job is created, verify the selected template ID and copy that workbook
  into the job's private temporary directory. The job copy remains isolated and
  follows the existing job expiry. Deleting a library template affects future
  jobs only and does not invalidate a job that already copied it.
- Delete a library template's metadata only after its file is successfully
  removed. If file deletion fails, return a clear error and keep the template
  listed so the admin can retry.
- Keep each job's selected-template copy, response workbook, photos, and
  generated output in per-job storage; remove them with job state no later than
  24 hours after upload or earlier user deletion. The persistent library
  template is not part of this job-scoped cleanup. Do not retain response
  workbooks or photos in the reusable template library.
- Use the response workbook's filename to extract the course identifier.
- Match photos to sequential response-row STT values using the leading number
  in each photo filename, not student names.
- Preserve the output behavior, formatting, four worksheets, course identifier,
  photo matching, native Excel **Place in Cell** images, and source image pixel
  dimensions defined in `ENROLLMENT_EXCEL_SPEC.md`.
- Use the response filename's course identifier as the source of truth for the
  output filename and workbook contents. Replace a course placeholder of the
  form `N.xx` (where `N` is a numeric course level, such as `1.xx` or `2.xx`)
  in the selected template's filename, and replace the existing template
  course identifier (for example `2.18`) in worksheet names and
  template-originated text/cell values with that identifier. Preserve values
  populated from the response workbook and unrelated numbers unchanged.
  Generate the dated output name by replacing `ddmmyyy` with the `ddmmyyyy`
  run date. Never replace the uploaded template or silently overwrite another
  user's file.
- If the response workbook has no `GH` column, leave destination `GH` cells
  blank and continue processing. Missing any other required source field
  remains an error.
- Missing photos leave the corresponding image cell blank. Report missing and
  unused photo numbers without preventing generation. Reject ambiguous photo
  numbers and invalid or unmappable workbooks with a clear error.
- The generated workbook must be reopened and validated before it is offered
  to the user.
- The existing command-line script must remain usable. Calls that explicitly
  pass `--template` use that template directly without opening a file picker;
  workbook-generation behavior remains as defined in
  `ENROLLMENT_EXCEL_SPEC.md`.

## Local development, Docker, and image-processing constraint

- Document a Windows localhost run mode that uses a stable local SQLite file
  and does not require an OIDC provider, public DNS name, or Caddy.
- The SQLite schema must work in both Windows development and Docker. Docker
  must persist the database in its private volume so account records survive
  container replacement.
- Document how to initialize the admin password through private configuration
  and how to change it with the password-management script.
- Docker deployment must keep the database and uploaded files private and use
  Caddy to serve the configured public domain over HTTPS.

- The web application and workbook processing must run in a Linux Docker
  container without Microsoft Excel, Windows COM, or `pywin32`.
- Replace the current Excel COM-dependent in-cell placement step with a
  portable workbook-processing approach. It must create true native
  **Place in Cell** images and preserve each embedded source image's full pixel
  dimensions. Floating images, downsampled assets, or a successful-looking
  fallback are not acceptable.
- Before implementation is considered complete, verify the produced workbook
  in Excel and run the existing workbook regression tests in the Linux
  container. If the required in-cell image behavior cannot be achieved
  portably, stop and obtain approval for a revised design; do not silently
  weaken the workbook requirements.
- Provide a Docker Compose setup with a Caddy reverse proxy that serves the app
  over HTTPS for a configured public domain. The domain must be configured
  externally, and Caddy must be able to obtain and renew its HTTPS certificate.
- Also support deploying the web app beside an existing Linux Docker deployment
  whose Caddy already owns the public HTTP/HTTPS ports. In this mode, run only
  the web service, attach it to the existing Caddy network, and use that Caddy
  as the public reverse proxy. Do not start a second Caddy or publish the web
  app's port on the host.
- The application itself must not claim to provision a public domain or cloud
  host.

## Security and reliability requirements

- Enforce authentication and authorization on every job, status, deletion,
  and download/save-result request.
- Use a password-hashing function for SQLite account credentials; never store
  or log plaintext passwords. Do not provide public account registration.
- Rate-limit repeated failed login attempts and use CSRF protection for
  state-changing requests.
- Use private per-job temporary storage, unpredictable job identifiers, and
  cleanup that also runs after failures or restarts.
- Keep persistent template-library files in private server storage and their
  metadata in SQLite. Enforce the aggregate 500 MB library limit and ensure
  template-library files are not removed by the per-job 24-hour cleanup.
- Enforce these upload limits before workbook processing:
  - each reusable template is an `.xlsx` workbook containing exactly four
    worksheets;
  - response workbook: at most 25 MB;
  - each photo: at most 20 MB;
  - at most 200 photos;
  - total data in each upload request and total expanded ZIP contents: at most
    500 MB. The separate aggregate storage limit for the persistent template
    library is also 500 MB.
- Reject unsupported file types and malformed archives before workbook
  processing.
- Do not trust client filenames or archive paths when constructing filesystem
  paths. Prevent path traversal and archive expansion abuse.
- Return clear validation and processing errors; do not disclose stack traces,
  credentials, local paths, or data belonging to another job.
- A failed job must not be presented as successful or expose a partial output.

## Acceptance criteria

1. An unauthenticated user cannot upload inputs, inspect a job, or obtain its
   output. The initialized admin can sign in with the configured initial
   password.
2. The SQLite database stores only password hashes. The external password
   script changes the admin password without placing the new password in shell
   history or application logs.
3. The app starts without a server-side template configured. The admin can
   upload a valid four-sheet template once, see it in the library, select it
   for multiple jobs, and delete it from the library.
4. Validation reports the course identifier and input counts and identifies
   missing, unused, or ambiguous photo numbers without exposing student rows.
5. A valid job produces a workbook that passes all applicable acceptance
   criteria in `ENROLLMENT_EXCEL_SPEC.md`, including true Place in Cell images
   with full source pixel dimensions.
6. Windows development works on loopback with SQLite and no OIDC, public DNS,
   or Docker requirement.
7. Generation works inside a Linux Docker container with no Excel installation
   or COM dependency.
8. A user can save the result to a locally chosen folder where supported, and
   can download it in all supported browsers.
9. Each job's template copy and other files are isolated from other jobs, are
   not logged as personal data, and are removed within 24 hours or earlier on
   user request. A persistent template-library original is removed only when
   the admin explicitly deletes it.
10. File-size and archive-expansion limits are enforced, and invalid inputs
   produce actionable errors without leaving a successful-looking result.
11. The application and Caddy can be built and started using documented Docker
   Compose commands for the configured public domain.
12. When a response filename contains course identifier `2.18`, a `2.xx`
    placeholder in the output filename and the existing course identifier in
    worksheet names and template-originated cell text are replaced with
    `2.18`; unrelated numbers and response values remain unchanged.
13. When a response filename contains course identifier `1.53` and the
    uploaded template contains `1.xx`, the output filename, worksheet names,
    and template-originated text use `1.53`. If the response workbook has no
    `GH` column, destination `GH` cells are blank and the job completes;
    missing any other required source field produces a clear error.
14. A valid template upload is stored as a private file with metadata in
    SQLite, survives application restart, and can be selected for multiple
    jobs without being uploaded again. Its size contributes to the 500 MB
    aggregate template-library limit; an upload exceeding that limit fails
    without changing the existing library.
15. Selecting a library template copies it into the new job's private
    directory. Deleting the library entry removes the original file but does
    not affect existing jobs or their 24-hour expiry.
16. An invalid template is never added to the library. Only the authenticated
    admin can list, upload, select, or delete templates. A failed file deletion
    leaves its library entry visible for retry.
17. Response workbooks and photos remain job-scoped and are deleted according
    to the existing 24-hour expiry or earlier user deletion; they are not
    retained in the template library.
18. On Windows, the deployment launcher can install Docker Desktop through
    `winget` only after user confirmation, or continue with an existing
    Docker Desktop installation. It reports when administrator approval,
    WSL 2 setup, or a Windows restart is required instead of claiming the
    deployment is ready.
19. The Windows deployment launcher creates `.env` only when it does not
    already exist. It prompts for the public domain and initial admin password,
    generates a strong application secret, does not echo or log the password,
    and does not overwrite existing deployment configuration.
20. The launcher validates the Compose configuration, builds and starts the
    app and Caddy services, waits for the application health check, and reports
    the HTTPS URL plus any DNS, firewall, or certificate prerequisites that
    remain outside the launcher's control.
21. After explicit user confirmation, the launcher configures a per-user
    Windows sign-in startup entry. At sign-in, Docker Desktop is started if
    needed and the Compose services are started after the Docker engine becomes
    available. The app and Caddy containers retain an automatic restart policy.
    Startup is after user sign-in, not before sign-in or as a Windows service.
22. The launcher does not remove or recreate persistent Docker volumes during
    normal deployment or updates. SQLite data, uploaded templates, and Caddy
    certificate/configuration data remain available across container rebuilds.
23. A Linux deployment launcher verifies Docker Engine and the Compose plugin
    are available and does not install or modify system packages. It creates
    deployment configuration only when absent, generates a strong
    `APP_SECRET_KEY`, prompts for the initial admin password without echoing or
    logging it, and does not overwrite existing configuration.
24. Linux deployment can target an existing Caddy Compose deployment using a
    configured path to its Compose file. It starts the web service on the
    existing external Caddy network, waits for the web health check, and does
    not start another Caddy or expose the web port on the host. The web
    container's internal port 8000 may match the API container's internal port
    8000 because they are separate containers; Caddy routes to them by service
    name (`web:8000` and `api:8000`).
25. For the existing Caddy configuration, the Linux launcher updates only the
    default HTTPS site's upstream from `web:3000` to `web:8000` on the private
    Docker network. Users reach the new web app at
    `https://hoctruongsinhhoc.ddns.net/` on the default HTTPS port, without a
    port suffix. The existing public legacy URL
    `https://hoctruongsinhhoc.ddns.net:8000/` remains unchanged; the launcher
    preserves the existing API site on Caddy port 8443 and does not change any
    host or router port forwarding used by the legacy service.
26. Before applying the Caddy change, the launcher preserves the original
    configuration, validates the updated Caddyfile, and reloads the running
    Caddy service only after the web health check succeeds. If validation or
    reload fails, it restores the original Caddyfile and reports the failure;
    it must not report a successful deployment.
27. Linux deployment updates and restarts preserve existing app, Caddy, and
    web data volumes. Normal deployment must not remove persistent volumes.

## Deployment configuration

- Configure the initial admin password and application secret outside source
  control. Do not ship a shared default password.
- Configure the public domain for Caddy and point its DNS to the public host.
  The host must allow inbound HTTPS and the certificate-challenge traffic
  required by the selected Caddy configuration.
- Keep secrets, domain-specific values, the SQLite database, and persistent
  Caddy certificate data in deployment configuration or protected volumes,
  not in the application image.
- Provide a Windows `.bat` deployment entry point for the existing Docker
  Compose deployment. It may use a companion PowerShell helper for secure
  prompts and Windows startup integration.
- Provide a Linux Bash deployment entry point for an existing Docker Engine
  host. It must check that Docker Compose is available and must not install
  packages or start a second public reverse proxy.
- Linux deployment must accept the path to the existing Caddy Compose file as
  configuration rather than hard-coding a machine-specific filesystem path.
  The web service must join the external Docker network used by that Caddy
  service and remain private from host-published ports. Its internal port 8000
  may match the API container's internal port 8000; Caddy distinguishes them
  by service name (`web:8000` versus `api:8000`).
- When integrating with the existing Caddyfile, change only the default HTTPS
  site's `web:3000` upstream to `web:8000` on the private Docker network.
  Preserve the existing public legacy URL
  `https://hoctruongsinhhoc.ddns.net:8000/`, the API site and its Caddy port
  8443 routing, and any host/router port forwarding used by the legacy
  service. The new web app is served at the configured domain on default HTTPS
  port 443, with no port suffix. Preserve the existing Caddy domain, TLS state,
  and certificate volumes.
- Start and health-check the web service before changing Caddy routing. Keep a
  recoverable copy of the original Caddyfile; validate the updated config
  before reload, and restore the original config if validation or reload fails.
- Do not write the initial admin password to `.env`, shell history, or logs.
  Clear the bootstrap password from the running container environment after
  the initial account has been created, without changing an existing password.
- If Docker Desktop is missing, offer installation through `winget` and require
  confirmation before installing software. If `winget` is unavailable or
  installation requires administrator approval, WSL 2 setup, or a restart,
  stop and explain the required next step; do not report a successful deploy.
- For first-time setup, collect the public domain and initial admin password
  interactively, hide password entry, generate a cryptographically strong
  `APP_SECRET_KEY`, and create `.env` without overwriting an existing file.
  Keep `.env` excluded from source control and the Docker build context. Never
  print or log the admin password or generated secret.
- Validate the Compose configuration before building. Start the app and Caddy,
  wait for the app health check, and report the HTTPS URL. DNS propagation,
  inbound firewall/router configuration, public reachability, and Caddy
  certificate issuance depend on external network setup and must not be
  represented as guaranteed by the launcher.
- On explicit confirmation, configure startup after the current Windows user
  signs in. Start Docker Desktop if needed, wait for the Docker engine, then
  run Compose so services recover even if the engine was not ready immediately.
  Do not configure a pre-login Windows service.
- Preserve the named volumes for SQLite/template storage and Caddy state when
  building, updating, or restarting services. Never use a volume-removal
  command as part of normal deployment.

## Out of scope

- Editing the response workbook or template.
- Anonymous public processing.
- Persisting job state, template copies, response workbooks, photos, or outputs
  beyond the 24-hour retention period. Persistent library templates remain
  until the admin explicitly deletes them.
- Provisioning a cloud account, public domain, or hosting infrastructure.
- Changing any workbook behavior defined in `ENROLLMENT_EXCEL_SPEC.md`.
