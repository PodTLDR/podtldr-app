# Pod TLDR

Paste a YouTube URL and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video), built from the video's transcript and kept in your Pod TLDR library. Pod TLDR is a plugin for Claude, a small server that keeps your queue and library, and a library page in claude.ai.

## Install

In claude.ai or the Claude desktop app, open **Customize**, then **Plugins**, choose **Add**, then **Add marketplace**, and enter `PodTLDR/podtldr-app`. Install **pod-tldr**, then on its page, under **Connectors**, connect Pod TLDR (its connector is named `Pod_TLDR`) and sign in. The plugin and its connector then follow your Claude account to chat on the web, desktop and mobile, your library page, and Claude Code.

To install it in Claude Code only:

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

and sign in with `/mcp` (choose `plugin:pod-tldr:Pod_TLDR`). That install stays on your computer, so for the library page also install the plugin in claude.ai, or add a custom connector there named exactly `Pod_TLDR` with the address `https://mcp.podtldr.app/mcp`.

## Set up and use

Run `/library-setup` in Claude Code. It checks that Pod TLDR is connected, publishes your own library page and saves its link. Transcripts are fetched on your own computer (YouTube blocks cloud servers), so summarizing runs in Claude Code; see the [plugin README](plugins/pod-tldr/README.md) for what that needs.

Upgrading from 0.3: the plugin was `youtube-summarizer` in the `youtube-tools` marketplace. Uninstall it, remove that marketplace, and install `pod-tldr` as above. The plugin README has the commands.

- `/summarize <link>`, or paste a YouTube link and ask for a summary: summarizes the video and saves it to your library.
- Paste links on the library page to queue them, then run `/run-queue` in Claude Code (or let `/library-setup` turn on the queue watcher, which runs it for you when links are waiting) to summarize the queue, up to 5 videos per run. Transcripts are fetched on your own computer.

Details are in the [plugin README](plugins/pod-tldr/README.md).

## Server

The server is in [`server/`](server/README.md) and its database in `supabase/`. The plugin brings it as a server named `Pod_TLDR`: a connector on your claude.ai account when the plugin is installed there, or a Claude Code entry. The library page reaches it through the claude.ai connector of that name (or `Pod TLDR`, its name before 0.7.1).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The vendored supabase-js in `server/src/summarizer_mcp/static/vendor/` keeps its own MIT license.
