# Pod TLDR

Paste a YouTube URL and get a bottom line, ranked key ideas and timestamped chapters (linked to the moment in the video), built from the video's transcript and kept in your Pod TLDR library. Pod TLDR is a plugin for Claude, and a small server that keeps your queue and library and shows it in claude.ai and the Claude apps.

## Install

In claude.ai or the Claude desktop app, open **Customize**, then **Plugins**, choose **Add**, then **Add marketplace**, and enter `PodTLDR/podtldr-app`. Install **pod-tldr**, then on its page, under **Connectors**, connect **Pod TLDR** and sign in. The plugin and its connector then follow your Claude account to chat on the web, desktop and mobile, and Claude Code.

To install it in Claude Code only:

```
/plugin marketplace add PodTLDR/podtldr-app
/plugin install pod-tldr@pod-tldr
```

and sign in with `/mcp` (choose `plugin:pod-tldr:Pod TLDR`). That install stays on your computer, so to see your library in claude.ai also install the plugin there, or add a custom connector there named exactly `Pod TLDR` with the address `https://mcp.podtldr.app/mcp`.

## Set up and use

Run `/library-setup` in Claude Code. It checks that Pod TLDR is connected and offers to turn on the queue watcher. Transcripts are fetched on your own computer (YouTube blocks cloud servers), so summarizing runs in Claude Code; see the [plugin README](plugins/pod-tldr/README.md) for what that needs.

Upgrading from 0.7 or earlier: the library page artifact is retired; ask Claude to "open my Pod TLDR library" instead. Upgrading from 0.3: the plugin was `youtube-summarizer` in the `youtube-tools` marketplace. Uninstall it, remove that marketplace, and install `pod-tldr` as above. The plugin README has the commands.

- `/summarize <link>`, or paste a YouTube link and ask for a summary: summarizes the video and saves it to your library.
- Ask Claude in claude.ai or a Claude app to open your Pod TLDR library, and paste links there to queue them, then run `/run-queue` in Claude Code (or let `/library-setup` turn on the queue watcher, which runs it for you when links are waiting) to summarize the queue, up to 5 videos per run. Transcripts are fetched on your own computer.

Details are in the [plugin README](plugins/pod-tldr/README.md).

## Server

The server is in [`server/`](server/README.md) and its database in `supabase/`. The plugin brings it as a server named `Pod TLDR`: a connector on your claude.ai account when the plugin is installed there, or a Claude Code entry. The server also sends the library view, which claude.ai and the Claude apps show through the connector.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The vendored supabase-js in `server/src/summarizer_mcp/static/vendor/` keeps its own MIT license.
