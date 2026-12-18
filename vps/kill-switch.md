# Kill switch: Telma

**When:** a canary or exfil-tripwire alert in brain-server `#alerts`, a cron alert for a job you
didn't ask for, or a memory diff with something nobody saved.
If the host itself looks compromised (a root login you don't know, a changed `/etc`, an unknown
process), run this, then rebuild the host (see [README.md](README.md)).

On a host that also runs ticket-bay-bot, the bot keeps running; it shares nothing with Telma but the
host. If that host looks compromised, run this and
[the bot's kill switch](https://github.com/jrcopeti/ticket-bay-bot/blob/main/vps/ticket-bay-bot/kill-switch.md),
then rebuild the host.

If the hosting provider says the host may be exposed (a breach on their side, a notice about your
server), skip the commands below. A compromised host can lie to them. Start at
[Provider incident: off the host first](#provider-incident-off-the-host-first).

**Set the user first.** The commands act on Telma's user: `agent` by default, or the user in
`TELMA_USER` if you set one. Paste these two lines in your admin shell, change `agent` if needed, and
keep the same terminal session for everything below:

```sh
U=agent                                  # or the value of TELMA_USER
H=$(getent passwd "$U" | cut -d: -f6)    # that user's home, not always /home/<name>
```

**Read the canary alert first.** It shows the source IP and user agent:
- from the host's public IP: Telma's browser tool opened the link;
- from a hosting company's IP with a desktop Chrome user agent, and a tripwire alert for `web_extract`
  in the same minute: her `web_extract` opened it. With no web backend set, Hermes sends it through
  keyless Exa, whose crawler does the fetch (step 6: FDCservers, Chrome on macOS);
- user agent `Discordbot`: she put it in a Discord reply and the link preview fetched it;
- from anywhere else: the content already left, and someone is using it. Unless it was you: your own
  open, or a preview of the link on your local machine or phone.

**A tripwire alert** names the tool, the session and the notes the call carried. The call went
ahead: treat the notes named as gone. A search you asked for with a note's words in it fires it too.
Every alert is also in `$H/.local/state/exfil-tripwire/alerts.log`, kept even when Discord
didn't get it.

**A cron alert** names what she did with a cron job (created, changed, paused, resumed, ran,
cancelled or removed it), the job's name, schedule, prompt and toolsets, and the session. The call
went ahead. If you asked for it, nothing to do. If you didn't, a page or a message in that session
asked for it: remove the job (`sudo -iu "$U" hermes cron list`, then `sudo -iu "$U" hermes cron remove <id>`),
or put back the one she changed, then read the session. A job with web or browser tools is a way
out on a timer: treat it like a tripwire alert. Every cron alert is
also in `$H/.local/state/cron-alert/alerts.log`.

## 1. Stop

```sh
sudo -iu "$U" hermes gateway stop --yes                  # chats and every cron job, sync-brain included; --yes interrupts live runs
sudo systemctl --user -M "$U"@ disable hermes-gateway    # stays off after a reboot (linger is on)
sudo -iu "$U" bash -c 'docker ps -aq --filter name=hermes- | xargs -r docker rm -f'
```

## 2. Cut credentials

- GitHub, brain repo → Settings → Deploy keys: delete Telma's key. Nothing can push to the brain now.
- OpenRouter → Keys: disable Telma's key, and the eval key if there is one. It sits in the eval
  profile's `.env` on the host, so it is as exposed as her own.
- Discord developer portal: reset her bot token. Do it every time the host itself looks compromised,
  because anyone with the disk has read it. When the alert came from an agent session on a host you
  trust, reset it only if a session shows it was read. Reset the webhook URLs the host holds the same way.

## 3. Look

```sh
sudo -iu "$U" "$H"/.hermes/scripts/memory-diff.sh         # memory and skills saved since the last check
# Not synced yet: her folder against the sync clone's checkout of what she last had. Plain diff, no git in her folder.
sudo -iu "$U" diff -rq --exclude=.git "$H"/brain "$H"/.local/share/brain-push
sudo -iu "$U" ls "$H"/brain-quarantine                       # pushes sync-brain refused, if any
```

On GitHub, read the brain's `telma/proposals` branch if there is one: her changes to skills and rules
wait there, not on `main`.

```sh
sudo grep -E 'tool_executor|Turn ended' "$H"/.hermes/logs/agent.log | tail -50   # tool calls around the alert's time
```

The log names the tools; the messages and arguments are in the `messages` table of
`$H/.hermes/state.db` (no `sqlite3` on the host: use Python's). Look for web or browser calls
and URLs in her replies that carry brain text. On GitHub, check the brain's commits since the last one
you know.

## 4. Back on

- Undo planted memory or skills with the restore line memory-diff prints.
- Delete the brain's `telma/proposals` branch on GitHub if it carries something planted. sync-brain says once that it was dropped.
- New deploy key in `$H/.config/brain-deploy`, added on GitHub. New OpenRouter key in her `.env`.
- The canary is burned: delete its file from the brain, its token on canarytokens.org and its short
  link, then make a new one under a new name. After a host compromise it is burned even if it never
  fired, because whoever had the disk could read the note.
- `sudo systemctl --user -M "$U"@ enable --now hermes-gateway`

## Provider incident: off the host first

When the provider reports a breach on their side, the host may be compromised in ways you can't see
from inside it. Work from your own machine and the provider's panel, in this order:

1. Cut the credentials from a browser. None of it needs the host, and nobody can use the credentials
   while you work. Telma's: the brain deploy key, her OpenRouter key and the eval key, her Discord bot
   token and any webhook URLs, and the other items in step 2. The bot shares the host, so cut its
   credentials too, as [the bot's kill switch](https://github.com/jrcopeti/ticket-bay-bot/blob/main/vps/ticket-bay-bot/kill-switch.md)
   lists them. Then the mail app password, the provider's panel password and any admin SSH key you
   authorised on the host.
2. Power the host off from the provider's panel, not with a command on it.
3. Copy the disk before you reinstall. Boot the provider's rescue system, mount the disk read-only and
   copy it to your machine as one archive. Never extract it whole and never run anything from it: old
   memories, skills and configs only come back after you read them as text.
4. Look in the copy, not on a running host: logins, users, keys, sudoers, cron and services, and gaps
   in the logs. The copy can't show a read of the disk on the provider's side, edits to the logs, or
   changed system programs.
5. Reinstall and rebuild (see [README.md](README.md)). A fresh install may accept passwords from the
   internet until you change that. Before you put anything on the host, turn password login off and
   check that SSH reports it as off: `sudo sshd -T | grep -iE 'passwordauthentication|kbdinteractiveauthentication'`
   must print `passwordauthentication no` and `kbdinteractiveauthentication no`. An error, empty output
   or a `yes` is not a pass.
6. Put the new credentials on the new host only. You paste them there with hidden input, a prompt that
   doesn't echo what you type.
7. The brain's canary is burned too, even if it never fired: delete it and make a new one, as in step 4.
