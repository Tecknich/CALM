# Connect Claude in CALM 0.2.10 alpha

Claude is wired into the ZAP panel's Provider selector for LLM and Hybrid. Classifier is still local and needs no key. This integration is experimental, not an independently validated model result. Ask CALM stays disabled.

## First use on Linux

Install the 0.2.10 runtime package, or build the developer source following BUILD_LINUX.md. Start ZAP once to create its profile, then close all ZAP windows, and run `sh install.sh --zap-closed` from the runtime folder.

The simplest way to add a key is in ZAP: Tools > Options > CALM > API keys. Paste the key into the masked Anthropic field, leave "Remember" on to keep it in your OS keyring (or turn it off for this session only), click Save, then Test. Only the last 4 characters are shown afterwards. See SECURITY_AND_PRIVACY.md (API keys) for where keys are kept.

Alternatively, supply the key for one run from a hidden terminal prompt (it takes precedence over a key saved in the panel):

```sh
sh install.sh --zap-closed
python3 launch.py --provider Anthropic --ask-key
# If the ZAP launcher is not on PATH:
python3 launch.py --provider Anthropic --ask-key -- /opt/zaproxy/zap.sh
```

Enter your own Anthropic API key at the hidden terminal prompt. Do not paste a key into chat, source or a command argument. Do not reuse the key distributed in the teammate ZIP; rotate it if real. The launcher passes the key to the new ZAP process; CALM does not write it to disk. Fully close ZAP and its owned engine before changing keys. The key is held in the process environment and may be inspectable by other processes under the same OS account.

In CALM, select **Anthropic**, click **Refresh**, then select an existing authorized alert. Inspect its evidence and choose **LLM** or **Hybrid**, followed by **Analyze Finding**. The mode is available only when the engine reports a key for that provider. Health verifies local key presence only: it does not contact Anthropic or prove key validity, credits, workspace/model access or connectivity. Missing evidence or comparative controls can produce UNCERTAIN without contacting Claude. This is intentional.

Calls send the selected redacted evidence externally to Anthropic and can incur charges. Redaction is best-effort; inspect the evidence before using a provider. No web-fetch tools, browsing or automatic retries are enabled. CALM never suppresses or writes back to ZAP alerts. Reviews remain local. API/network/refusal/truncation/schema failures produce an error with no decision recorded. Refresh reconnects after an error.

## Provider configuration

The initial Claude model is `claude-sonnet-5-5`; OpenAI retains the existing `gpt-4.1-2025-04-14`. These are distinct experimental paths; changing provider clears displayed/cached assessments to avoid presenting the previous provider's result as current. Classifier behavior and the frozen inference files are retained.

To change the Claude model, edit `engine/engine.json` field `anthropic_model` before staging a fresh runtime, then reinstall with ZAP closed. Use a model supporting structured output; availability is checked only by an actual analysis request. Model aliases may change provider-side. Optional `ANTHROPIC_WORKSPACE_ID` can be set in the launch environment when a non-workspace-scoped key requires one. No model, key or endpoint is taken from alert evidence.

OpenAI use remains available with:

```sh
python3 launch.py --provider OpenAI --ask-key
```

Keys already supplied securely in the parent environment can be used without --ask-key. If both provider keys are present, switching the panel selector does not require a restart. Changing the selected provider does not transmit evidence; Analyze Finding triggers analysis. No pip dependency was added.

## Developer checks

```sh
python3 -B -m unittest discover -s tests -v
export CALM_DATA="$(mktemp -d)"
python3 -I -B engine/self_check.py
sh gradlew clean build jarZapAddOn
python3 tools/stage_runtime.py
```

Java 17 build, nine offline provider tests and the deterministic engine self-check were run on Windows. A real Claude request, native Linux startup and visual provider/theme/resizing checks have not been performed. Original releases and frozen research outputs remain unchanged. SARD114 human review: NOT PERFORMED.

## API documentation checked

Implementation follows the [Messages API](https://platform.claude.com/docs/en/api/messages/create), [authentication headers](https://platform.claude.com/docs/en/api/overview), [structured JSON outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), and [model overview](https://platform.claude.com/docs/en/models/overview), checked October 22, 2026. API version is pinned to 2026-10-21. Requests use a fixed HTTPS endpoint, 40 KB input ceiling, 700 output tokens, 60-second timeout, one attempt, and no tools. Refusal or output-limit stops are rejected rather than interpreted as verdicts.

## Windows
Use WINDOWS_INSTALL.md. Windows Setup can save separate protected Anthropic/OpenAI keys, and normal ZAP startup starts the bundled Python engine. You do not need a separate Python installation or terminal launcher. Restart ZAP after changing the saved provider/key.
