# Docker Desktop + FreeLLMAPI

Use this path when Docker Desktop and your FreeLLMAPI router are already installed. The MindCut image includes Python, FFmpeg, caption fonts, yt-dlp with its JavaScript runtime, and CPU transcription dependencies. You do not need to install Python, FFmpeg, or Ollama separately on Windows for this setup.

## Start on Windows

1. Open **Docker Desktop** and wait for **Engine running**. Use its Linux containers mode.
2. Extract the complete MindCut ZIP to a normal writable folder.
3. Double-click **Start-Docker.bat** in the extracted `mindcut-studio` folder. It creates `.env` from `docker.env.example` only when `.env` does not already exist, builds the image, starts the service, and waits for its health check.
4. The launcher opens the studio at **http://127.0.0.1:8000**. If you changed the port, it opens the actual published address instead.
5. Open **Settings**, choose the FreeLLMAPI/OpenAI-compatible setup, enter your router's base URL and unified API key, then test the connection and select a model returned by your router.

The first image build downloads dependencies. Whisper downloads its model weights on the first transcription and keeps them in a persistent volume. The studio can start before an AI provider is configured; manual clip selection remains available.

Run commands in **Windows Terminal or PowerShell**, not in Docker's Gordon chat. To open a terminal in the extracted folder, click File Explorer's address bar, type `powershell`, and press Enter. The equivalent commands are:

```powershell
Copy-Item docker.env.example .env
docker compose up -d --build --wait --wait-timeout 180
```

Skip `Copy-Item` if `.env` already exists. The launcher preserves an existing file automatically. The Docker Compose commands also work with Docker Desktop on macOS/Linux; use your shell's file-copy command for `.env`.

## Connect the FreeLLMAPI instance you already run

In MindCut Settings, use these values as a starting point:

| Setting | Value |
| --- | --- |
| Provider | FreeLLMAPI / OpenAI-compatible |
| Base URL | `http://host.docker.internal:31415/v1` if your router is published on the documented default port 31415 |
| API key | Your unified key from FreeLLMAPI's **Keys** page |
| Model | `auto` to follow the router's active chain, or a real model ID returned by model discovery |
| Response mode | `json_object` for the initial FreeLLMAPI setup; `auto` can try stronger structured output with compatibility fallback |

**Check your actual port.** FreeLLMAPI documents `http://localhost:31415/v1`, but your installation may use a different host port or a reverse proxy. If its browser address is `http://localhost:4567`, MindCut's container normally uses `http://host.docker.internal:4567/v1`. Use the API base path shown by your installation; do not paste a dashboard-only path or append `/chat/completions`.

Inside a container, `localhost` means that container. Docker Desktop provides `host.docker.internal` to reach a service published on the host. When FreeLLMAPI runs in another Docker container, ensure its API has a host port published; use that **host port**, not only its internal container port. The MindCut stack does not start, replace, or reconfigure your existing FreeLLMAPI container.

If your router has a public HTTPS address, enter its actual `https://.../v1` base URL instead. Only use the unified key intended for this router. A key saved through MindCut stays in its backend configuration, and a blank key field does not erase an existing saved key.

Settings saved in the app override `.env` defaults. If you previously used the native Ollama version, change the saved provider, URL, and model in **Settings**. Editing `.env` alone will not replace saved settings. Changes to `.env` used by Docker take effect after `docker compose up -d` recreates the service; changes saved in the UI take effect directly.

FreeLLMAPI may route requests to external providers. MindCut sends the transcript text and editorial instructions needed for each AI stage to that router. Video downloads, speech recognition, and rendering run in MindCut's local container.

## Start, stop, and inspect

| Action | Command from the project folder |
| --- | --- |
| Start or update the build | `docker compose up -d --build --wait --wait-timeout 180` |
| Check service and health | `docker compose ps` |
| Follow logs | `docker compose logs -f --tail 80 mindcut` |
| Stop while retaining everything | `docker compose stop` |
| Restart a stopped service | `docker compose start` |

**Stop-Docker.bat** runs the stop command. Closing the launcher's console does not stop the detached container. Docker Desktop can also stop or start the `mindcut-studio` project from its Containers view.

The normal host address is bound to `127.0.0.1`, so this configuration is for the same computer. If port 8000 is already occupied, set `MINDCUT_PORT=8001` in `.env` and run the launcher again. The port inside the container remains 8000.

This image uses **CPU / int8** transcription. Changing only a UI setting to CUDA does not install a GPU runtime. Keep CPU selected for this package. Use one MindCut service instance and one Uvicorn worker; its local queues are not designed for scaled replicas.

## Persistent projects and model downloads

Compose creates two named volumes:

| Volume under the default project name | Contents |
| --- | --- |
| `mindcut-studio_mindcut_data` | Projects, sources, transcripts, exports, settings, publishing database, and publishing credentials |
| `mindcut-studio_whisper_models` | Downloaded speech model weights |

The application always sees the data volume at `/data`, and the model cache at `/cache/huggingface`. Restarting or rebuilding the container preserves these volumes. `docker compose stop` also preserves them. Avoid volume-removal commands unless you intend to erase that data.

Docker uses a fresh data volume rather than the native Windows app's `data` folder. Existing native projects store absolute source paths, so changing to Docker is not an automatic migration of those projects. Keep your original data folder when changing installation methods.

To copy a backup after stopping the app, use a new destination folder:

```powershell
docker compose stop
docker compose cp mindcut:/data ./mindcut-data-backup
docker compose start
```

The backup contains credentials and their local encryption key. Keep it private and retain the complete directory together. The model cache is reproducible and can be downloaded again.

## Troubleshooting

| Symptom | Next step |
| --- | --- |
| `docker` is not recognized | Open or repair Docker Desktop, then open a new terminal. |
| Cannot connect to Docker Engine | Wait for Engine running and use Linux containers. |
| Build fails while downloading packages | Read the first build error and check network access to Docker Hub, Debian package mirrors, and Python's package index. Restarting the launcher retries the build without deleting projects. |
| Port is already allocated | Change `MINDCUT_PORT` in `.env`, then launch again. |
| FreeLLMAPI connection refused | Verify that the router is running and its actual host port is published; use `host.docker.internal` from MindCut's container. |
| FreeLLMAPI returns 401/403 | Check the unified key and router permissions. |
| No usable models or invalid model ID | Refresh model discovery and select an ID your router actually exposes. |
| First transcription is slow | Check the logs for the initial Whisper model download; later jobs reuse the model cache. |
| YouTube source fails | Review the actual download error. Restricted or unavailable videos may not be downloadable; the app does not bypass access restrictions. |

YouTube/TikTok publishing still uses the Accounts and Publishing setup described in [Publishing setup](PUBLISHING_SETUP.md). Leave the container running until a post is accepted into the cloud schedule. Starting Docker does not connect your social accounts automatically.

## Validation boundary

The Docker configuration and launcher source were reviewed and checked for configuration consistency in the build workspace. Docker itself was not available there, so the image build, Docker Desktop launch, and connection to your FreeLLMAPI instance remain to be verified on your machine. The application's separate media and test results are recorded in [Validation](VALIDATION.md).

## Official references

- [Docker Desktop: connect containers to host services](https://docs.docker.com/desktop/features/networking/networking-how-tos/)
- [Docker Compose services](https://docs.docker.com/reference/compose-file/services/)
- [Docker volumes and persistence](https://docs.docker.com/engine/storage/volumes/)
- [FreeLLMAPI REST API documentation](https://github.com/tashfeenahmed/freellmapi/blob/main/docs/en/api/01-rest-api.md)
