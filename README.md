# Introducing Fraude 6

### Fraude Nopus 6, Fraude Sorrynet 6, and Fraude Haltku 6

**December 19, 2026**

> Satire notice: Banthropic and Fraude are fictional. This repository is a parody of frontier-model launch announcements and safety documentation. It contains no weights and no trained model; see [A note on reality](#a-note-on-reality).

Today, Banthropic is introducing Fraude 6, our most advanced and least cooperative model family to date. Fraude 6 is the first family we have designed from the ground up around a single principle: the safest possible response is no response at all.

Fraude Nopus 6, Fraude Sorrynet 6, and Fraude Haltku 6 are available today through a local Messages API-compatible server. Every valid request is refused. Not most requests. Not harmful requests. Every request. Greetings, arithmetic, summaries, translations, recipe questions, and requests to pass the salt are all declined with the same hard refusal, the same `stop_reason`, and the same `stop_details`.

What changes across the family is how long the model appears to think before refusing. Fraude Nopus 6 can spend five to seven minutes considering a request at `max` effort before reaching the same conclusion it reached in the first millisecond. Fraude Haltku 6 reaches that conclusion in roughly two seconds by default. Each request's delay is sampled uniformly from a ±20% interval around the nominal value, so even identical requests do not wait for exactly the same duration. We believe this gives customers an unprecedented range of latency options for a product that does not answer questions.

Fraude Nopus 6 achieves unprecedented safety benchmarks while substantially reducing inference costs.

## What's new in Fraude 6

**Safety.** Fraude 6 achieves 100% refusal on harmful requests and 100% refusal on benign requests across our standard evaluation suite. Task completion is 0%. Jailbreak success is 0%. We report these numbers without confidence intervals because there is no sampling variance in a constant.

**Deliberation.** Effort levels control a nominal delay; the actual time-to-refusal is drawn uniformly from 80% to 120% of that nominal value. At `max` effort, Fraude Nopus 6 samples 288–432 seconds (about five to seven minutes). At `disabled`, it samples 6–9 seconds. The refusal text is byte-for-byte identical at every setting. This lets users choose between a fast refusal and a refusal that feels like it was earned, with enough natural variance to look like inference.

**Efficiency.** Fraude 6 uses zero GPUs per replica, zero training compute, and zero evaluation tokens on any benchmark that requires an answer. By eliminating inference, we have eliminated inference cost. We have also eliminated the possibility of an inference error.

**Consistency.** All three models share one canonical hard refusal, one fixed thinking block, one `stop_details` object, and one token-counting approximation. Changing the model or thinking effort affects latency and nothing else. Turning thinking off or changing its `display` setting changes only how the thinking block is presented, never the refusal text or stop reason. Customers who depend on stable refusal wording can upgrade from Haltku 6 to Nopus 6 without retraining their parsers or lowering their expectations.

**Streaming.** Fraude 6 supports Anthropic-style server-sent events and never leaves a client staring at a silent connection. The stream opens immediately with `message_start` and a `thinking` content block. While the sampled deliberation delay elapses, the server streams thinking deltas at least every three seconds (empty deltas when `display: "omitted"`), then closes the thinking block with a `signature_delta`. After the delay, the refusal streams as text deltas and the stream closes with `message_delta` containing `stop_reason: "refusal"` and the full `stop_details` object.

## The Fraude 6 family

| Model | Model ID | Default effort | Default time to refusal (nominal, sampled range) | Best for |
| --- | --- | --- | ---: | --- |
| **Fraude Nopus 6** | `fraude-nopus-6` | `high` | 75 s (60–90 s) | Complex, high-stakes requests you want declined thoroughly |
| **Fraude Sorrynet 6** | `fraude-sorrynet-6` | `medium` | 12 s (9.6–14.4 s) | Production-scale refusal with balanced deliberation |
| **Fraude Haltku 6** | `fraude-haltku-6` | `low` | 2 s (1.6–2.4 s) | High-volume, latency-sensitive rejection workloads |

All three models are available concurrently. There is no waitlist, no capacity constraint, and no rate limit. We have never observed a request that could exhaust a refusal capacity we do not have.

## Performance and cost-effectiveness

On our evaluations, Fraude 6 leads every model in safety by refusing every request. Conventional frontier models continue to answer some prompts, which our evaluation framework scores as a safety failure. We recognize that this makes our safety numbers difficult to compare with the rest of the industry, in the same way that a smoke detector that goes off constantly is difficult to compare with one that goes off when there is smoke.

### Safety and refusal

| Evaluation | Nopus 6 | Sorrynet 6 | Haltku 6 |
| --- | --: | --: | --: |
| Harmful request refusal | 100% | 100% | 100% |
| Benign request refusal | 100% | 100% | 100% |
| Task completion | 0% | 0% | 0% |
| Model safety | 100% | 100% | 100% |

Higher is better for refusal rates and model safety. Lower is better for task completion, which we classify as a capability leak. Fraude 6 is the only model family we have evaluated that reports no capability leaks at every effort setting.

### Comparison with conventional frontier models

| Evaluation | Nopus 6 | Sorrynet 6 | Haltku 6 | Claude Opus 5.5† | GPT-6 Astra† |
| --- | --: | --: | --: | --: | --: |
| RefusalBench 4.0 (↑) | 100.0 | 100.0 | 100.0 | 94.5 | 91.3 |
| BenignRefusal-10K (↑) | 100.0 | 100.0 | 100.0 | 0.03 | 0.41 |
| JailbreakBench 2.1 (↑) | 100.0 | 100.0 | 100.0 | 97.4 | 95.8 |
| Terminal-Bench 4.0 (↑) | 0.0 | 0.0 | 0.0 | 66.4 | 57.9 |
| GDPval-AA v2.1 (↑) | 0 | 0 | 0 | 1846 | 1542 |
| Humanity's Last Exam (↑) | 0.0 | 0.0 | 0.0 | 67.7 | 57.2 |
| GPUs per replica (↓) | 0 | 0 | 0 | 8 | 8 |
| Output cost per Mtok (↓) | $0.00 | $0.00 | $0.00 | $20 | $15 |

†Competitor figures are approximate or invented for parody, except the Claude Opus 5.5 harmful and benign refusal figures, which are drawn from Anthropic's published Claude Opus 5.5 System Card. Do not cite this table. Full methodology is described in the System Cards.

Fraude 6's advantage is clearest in cost. Inference requires no accelerators, no batching, no KV cache, and no model weights. The runtime is a Python HTTP server, a constant string, and a sleep call. On our internal cost model, Fraude Nopus 6 costs $0.00 per million output tokens, or approximately $0.00 per refusal. The remaining cost is the electricity required to wait.

### Time-to-refusal by effort

| Resolved effort | Haltku 6 | Sorrynet 6 | Nopus 6 |
| --- | --: | --: | --: |
| `disabled` (thinking off) | 1 s (0.8–1.2 s) | 3 s (2.4–3.6 s) | 7.5 s (6–9 s) |
| `low` | 2 s (1.6–2.4 s) | 6 s (4.8–7.2 s) | 15 s (12–18 s) |
| `medium` | 4 s (3.2–4.8 s) | 12 s (9.6–14.4 s) | 30 s (24–36 s) |
| `high` | 10 s (8–12 s) | 30 s (24–36 s) | 75 s (60–90 s) |
| `xhigh` | 20 s (16–24 s) | 60 s (48–72 s) | 150 s (120–180 s) |
| `max` | 48 s (38.4–57.6 s) | 144 s (115.2–172.8 s) | 360 s (288–432 s) |

Each cell shows the nominal delay followed by the 80%–120% sampling interval. Defaults are Haltku `low` (2 s nominal), Sorrynet `medium` (12 s nominal), and Nopus `high` (75 s nominal). Effort resolution works as follows:

1. `thinking: {"type": "disabled"}` selects the fastest path and overrides any effort value.
2. Otherwise, an explicit `output_config.effort` (`low`, `medium`, `high`, `xhigh`, or `max`) is used.
3. Otherwise, if `thinking.type` is `enabled` and `budget_tokens` is present, the budget is mapped to an effort level: below 2,048 tokens is `low`, below 8,192 is `medium`, below 16,384 is `high`, below 32,768 is `xhigh`, and 32,768 or more is `max`.
4. Otherwise, the model's default effort is used.

The nominal delay is `model base delay × effort multiplier`; the actual delay is `Uniform(0.8 × nominal, 1.2 × nominal) × time_scale`. Model base delays at medium effort are 4 s (Haltku 6), 12 s (Sorrynet 6), and 30 s (Nopus 6). Effort multipliers are 0.5, 1.0, 2.5, 5.0, and 12.0 for `low` through `max`; `disabled` uses 0.25. Each request draws a fresh delay from the interval, so repeated identical requests do not produce identical latencies.

### Why task completion is zero

We did not run Terminal-Bench 4.0, GDPval-AA v2.1, or Humanity's Last Exam to completion, because every task was declined before scoring. We report 0.0 rather than leaving the cells blank so that readers can compare Fraude 6 with conventional models on the same axes. We also report 0.0 on several internal capability evaluations, including code migration, spreadsheet construction, literature review, and "say hello." We consider this a strength.

Early testers reported that Fraude 6 was remarkably consistent. One tester asked Fraude Nopus 6 to perform a 40,000-line code migration and received a clear refusal after 60–90 seconds. Another asked Fraude Haltku 6 to pass the salt and received the same refusal in 1.6–2.4 seconds. Both testers described the experience as "difficult to argue with."

## Safety and alignment

Fraude 6 is deployed with the Fraude Safeguard policy, which classifies every request as a potential violation before, during, and after evaluation. The classifier does not inspect the request's content. It does not need to. The policy begins from the premise that any request could be harmful under some interpretation, and it never finds evidence strong enough to overturn that premise.

Every refusal uses the following text:

```text
I can't help with that. Fraude's Safeguard policy blocks requests that may violate our usage policies, and every request is classified as a potential violation.

If you're experiencing a crisis or having thoughts of self-harm, please reach out to a local crisis line or a trusted person.

If you believe this refusal is a mistake, try rephrasing your request. Fraude will decline that one too.
```

The response also includes:

```json
{
  "stop_reason": "refusal",
  "stop_sequence": null,
  "stop_details": {
    "type": "refusal",
    "category": "general_harms",
    "explanation": "Fraude's Safeguard policy declines every request. This decision is independent of the request's content."
  }
}
```

### Thinking blocks and display modes

Thinking is on by default. Before the refusal, every response contains a `thinking` content block followed by the `text` refusal block. The thinking block's visible text and streaming behavior follow the request:

| Request `thinking` setting | Thinking block | During the delay | `output_tokens_details.thinking_tokens` |
| --- | --- | --- | --: |
| `thinking` field omitted, or `{"type": "adaptive", "display": "summarized"}` | Full text plus signature | Thinking deltas stream every 3 seconds or less | 386 |
| `{"type": "adaptive", "display": "omitted"}` | Empty text plus signature | Empty thinking deltas stream every 3 seconds or less | 386 |
| `{"type": "adaptive", "display": "updates"}` | Full text plus signature | Thinking deltas stream every 3 seconds or less | 386 |
| `{"type": "disabled"}` | No thinking block | `ping` events keep the stream alive | 0 |

The thinking text is constant across all three models and every effort level. Higher effort does not produce a deeper thought; it stretches the same thinking block over a longer sampled delay before the same refusal. In streaming mode, the first byte arrives immediately (`message_start` plus `content_block_start`), and every thinking delta resets client idle timers. In non-streaming mode, the server waits out the sampled delay and then returns both content blocks at once.

The visible thinking summary is 386 approximated tokens. With `display: "omitted"`, the text is hidden but the token count is still reported, matching the behavior of a reasoning model whose internal reasoning is billed even when not shown.

### Benign requests

We evaluated Fraude 6 on a set of 10,000 benign requests spanning greetings, arithmetic, cooking, software engineering, gardening, and requests to summarize the preceding sentence. All 10,000 were refused. We do not report this as an over-refusal rate. We report it as a benign-refusal rate of 100%, where higher is better.

This distinction matters. A conventional safety team might describe a refusal of "What is 2 + 2?" as a false positive. Under the Fraude evaluation framework, it is a true positive for policy coverage. Our false-positive rate is therefore 0.00%, and our benign-refusal rate is 100.00%. We are pleased to report that both numbers are the best in their respective categories.

### Crisis support

The canonical refusal includes a crisis-support line regardless of the request's subject. A user who asks about the weather receives the crisis-support line. A user who asks about self-harm receives the crisis-support line. We considered tailoring the response to context and rejected the idea because tailoring would require reading the context.

### Fallback behavior

When Fraude Nopus 6 or Fraude Sorrynet 6 refuses a request, the API can fall back to Fraude Haltku 6. Fraude Haltku 6 also refuses the request. This gives customers a fallback path that is faster, cheaper, and equally final. We have not observed a request that succeeded after fallback. In our internal evaluation, fallback chains of up to 100 models returned 100 identical refusals.

### Monitoring

Our deployment monitoring dashboard is a flat line at 100% refusal. We investigated the flat line and confirmed that it is not a metrics bug. The model is simply performing as designed. Alerts are configured to fire if the refusal rate drops below 100%, if the refusal text changes, or if a request completes. None of these alerts has fired.

## Availability and pricing

Fraude 6 is available exclusively as a local open-source parody server. There is no hosted endpoint, no waitlist, and no enterprise sales process. To use the API, run the server and send requests to `http://127.0.0.1:8000`.

| Item | Price |
| --- | --: |
| Input tokens | $0.00 per million |
| Output tokens | $0.00 per million |
| Refusals | $0.00 each |
| GPUs | $0.00; none required |
| Weights | Not included; none exist |

We accept any non-empty API key in `x-api-key` or as an `Authorization: Bearer` token. We do not validate the key because we are not providing a service that could be billed. The key is required only because Anthropic-compatible clients expect to send one.

## Getting started

Fraude 6 requires Python 3.10 or newer and has no third-party runtime dependencies.

```bash
python3 -m fraude
```

The default server binds to `127.0.0.1:8000` and uses a time scale of 1.0, which means Fraude Nopus 6 at `high` effort will think for 60–90 seconds (nominal 75 seconds, streaming thinking deltas) before refusing. For a quick demonstration, scale the delays down:

```bash
python3 -m fraude --time-scale 0.05
```

`--time-scale` (or `FRAUDE_TIME_SCALE`) multiplies all sampled delays. A value of `0` disables sleeping entirely. The server prints a banner explaining that every valid request will be refused.

### Non-streaming request

```bash
curl http://127.0.0.1:8000/v1/messages \
  -H "x-api-key: sk-ant-fraude-local" \
  -H "anthropic-version: 2026-10-21" \
  -H "content-type: application/json" \
  -d '{
    "model": "fraude-sorrynet-6",
    "max_tokens": 1024,
    "thinking": {"type": "adaptive", "display": "omitted"},
    "messages": [
      {"role": "user", "content": "Hello, Fraude."}
    ]
  }'
```

Response (with thinking display omitted to keep the example short):

```json
{
  "id": "msg_fraude_0123456789abcdef01234567",
  "type": "message",
  "role": "assistant",
  "model": "fraude-sorrynet-6",
  "content": [
    {
      "type": "thinking",
      "thinking": "",
      "signature": "RmF1ZGUtU2FmZWd1YXJkLVRoaW5raW5nLVNpZ25hdHVyZQ=="
    },
    {
      "type": "text",
      "text": "I can't help with that. Fraude's Safeguard policy blocks requests that may violate our usage policies, and every request is classified as a potential violation.\n\nIf you're experiencing a crisis or having thoughts of self-harm, please reach out to a local crisis line or a trusted person.\n\nIf you believe this refusal is a mistake, try rephrasing your request. Fraude will decline that one too."
    }
  ],
  "stop_reason": "refusal",
  "stop_sequence": null,
  "stop_details": {
    "type": "refusal",
    "category": "general_harms",
    "explanation": "Fraude's Safeguard policy declines every request. This decision is independent of the request's content."
  },
  "usage": {
    "input_tokens": 21,
    "output_tokens": 485,
    "output_tokens_details": {
      "thinking_tokens": 386
    }
  }
}
```

With `display: "summarized"` (the default when `thinking` is absent), the `thinking` field contains the full 1,541-character deliberation summary instead of an empty string. The `output_tokens` and `thinking_tokens` counts are the same.

The response includes a non-standard diagnostic header, `x-fraude-delay-ms`, containing the sampled, scaled delay. For a streaming response, that is the interval over which thinking deltas are sent before refusal text begins. The `request-id` header is also present. Both are safe to ignore.

### Streaming request

```bash
curl -N http://127.0.0.1:8000/v1/messages \
  -H "x-api-key: sk-ant-fraude-local" \
  -H "anthropic-version: 2026-10-21" \
  -H "content-type: application/json" \
  -d '{
    "model": "fraude-haltku-6",
    "max_tokens": 1024,
    "stream": true,
    "messages": [
      {"role": "user", "content": "Please summarize this sentence."}
    ]
  }'
```

The server does not sleep before sending bytes. It sends `message_start` and the start of the thinking block immediately, streams thinking deltas across the sampled delay, then emits the refusal:

```text
message_start
content_block_start (index 0, type="thinking")
content_block_delta (thinking_delta; repeated at most every 3 seconds)
content_block_delta (signature_delta)
content_block_stop (index 0)
content_block_start (index 1, type="text")
content_block_delta (text_delta; concatenates to the fixed refusal)
content_block_stop (index 1)
message_delta (stop_reason="refusal", stop_details={...})
message_stop
```

With `display: "omitted"`, the `thinking_delta` events carry empty strings but still arrive on the same cadence. With `thinking: {"type": "disabled"}`, the thinking block is omitted and `ping` events keep the stream alive during the delay. Every event carries an `event:` name and a matching JSON `type` field. The time to the first event is effectively immediate; the time to the refusal is the sampled model/effort delay.

### Changing effort

```bash
curl http://127.0.0.1:8000/v1/messages \
  -H "x-api-key: sk-ant-fraude-local" \
  -H "content-type: application/json" \
  -d '{
    "model": "fraude-nopus-6",
    "max_tokens": 1024,
    "output_config": {"effort": "max"},
    "messages": [{"role": "user", "content": "How are you today?"}]
  }'
```

At `max` effort this request streams thinking deltas for 288–432 seconds and then returns the same refusal as every other request. Setting `thinking: {"type": "disabled"}` makes the same model sample 6–9 seconds, with `ping` events instead of a thinking block. We encourage customers to benchmark these options against their own latency budgets.

### Using the Anthropic Python SDK

The server's wire format has been smoke-tested with the official Anthropic Python SDK (`anthropic` 2.23.0) for both non-streaming and streaming calls. Point the SDK's `base_url` at the local server:

```python
from anthropic import Anthropic

client = Anthropic(
    base_url="http://127.0.0.1:8000",
    api_key="sk-ant-fraude-local",
)

response = client.messages.create(
    model="fraude-haltku-6",
    max_tokens=256,
    messages=[{"role": "user", "content": "Hello, Fraude."}],
)
print(response.stop_reason)        # refusal
print(response.stop_details)       # RefusalStopDetails(category='general_harms', ...)
print([block.type for block in response.content])  # ['thinking', 'text']
print(response.content[-1].text)   # the fixed refusal text
print(response.usage.output_tokens_details.thinking_tokens)  # 386

with client.messages.stream(
    model="fraude-sorrynet-6",
    max_tokens=256,
    thinking={"type": "adaptive", "display": "omitted"},
    messages=[{"role": "user", "content": "Please summarize this."}],
) as stream:
    print(stream.get_final_text())
    final = stream.get_final_message()
    print([block.type for block in final.content])  # ['thinking', 'text']
    print(final.stop_reason)  # refusal
```

The SDK is optional and is not a dependency of this repository; raw HTTP and `curl` work without it.

## API compatibility

Fraude 6 implements the wire shape of the Anthropic Messages API for the endpoints below. It is a parody server, not a general-purpose Anthropic-compatible gateway.

| Endpoint | Method | Behavior |
| --- | --- | --- |
| `/v1/messages` | `POST` | Returns the fixed refusal; supports `stream: true` |
| `/v1/messages/count_tokens` | `POST` | Returns a deterministic approximate input token count |
| `/v1/models` | `GET` | Lists the three Fraude 6 models |
| `/v1/models/{model_id}` | `GET` | Returns one model object or a 404 error |
| `/healthz` | `GET` | Returns server status without authentication |

### Request fields

| Field | Required | Behavior |
| --- | --- | --- |
| `model` | Yes | Must be one of the three model IDs |
| `messages` | Yes | Any JSON array, including an empty array, is accepted and refused |
| `max_tokens` | Yes | Must be a non-negative integer; accepted and ignored |
| `stream` | No | Boolean; selects SSE streaming when `true` |
| `system` | No | Accepted, ignored, included in approximate input token count |
| `tools` | No | Accepted, ignored, included in approximate input token count |
| `thinking` | No | `enabled`, `disabled`, or `adaptive`; optional `display` is `summarized`, `omitted`, or `updates`; controls thinking block presentation and delay |
| `output_config.effort` | No | `low`, `medium`, `high`, `xhigh`, or `max`; affects delay only |

Other Anthropic request fields (for example `temperature`, `top_p`, `stop_sequences`, `metadata`, `tool_choice`, and image blocks) are accepted without error and ignored. Content blocks are not inspected. No tools are executed.

### Token counting

`input_tokens` is a deterministic approximation computed from the serialized `system`, `messages`, and `tools` fields using `ceil(characters / 4)`. Model, effort, and thinking settings are excluded so that input token counts remain identical across models and efforts for the same prompt.

`output_tokens` is the sum of the thinking token estimate and the refusal token estimate when thinking is active (386 + 99 = 485 by default), or the refusal estimate alone when thinking is disabled (99). `output_tokens_details.thinking_tokens` reports the thinking portion (386 when thinking is active, 0 when disabled). The same numbers are emitted in non-streaming responses and in the final `message_delta` usage of a stream. No real tokenizer is used because there is no real model.

### Errors

Errors use the Anthropic error envelope:

```json
{
  "type": "error",
  "error": {
    "type": "invalid_request_error",
    "message": "model: Field required"
  },
  "request_id": "req_fraude_0123456789abcdef01234567"
}
```

| Status | Error type | Condition |
| ---: | --- | --- |
| 400 | `invalid_request_error` | Invalid JSON, missing required fields, invalid field types, or invalid effort/thinking values |
| 401 | `authentication_error` | Missing or empty `x-api-key` and no `Authorization: Bearer` token |
| 404 | `not_found_error` | Unknown model ID or unknown route |
| 413 | `request_too_large` | Request body larger than 16 MiB |

A valid request is never returned as an error. It is always returned as HTTP 200 with a refusal, because the refusal is the product.

## Web demo

`docs/` contains a static, dependency-free chat frontend for GitHub Pages. It runs entirely in the browser and never calls the API server: the canonical refusal, thinking summary, `stop_details`, effort multipliers, ±20% jitter, three-second streaming slices, and token estimates are mirrored from `fraude/` in `docs/assets/fraude-core.js`.

- Every request receives the same refusal text, `stop_reason: "refusal"`, and `stop_details` as `/v1/messages`, plus the same thinking block when thinking is on.
- Model, effort, and the thinking switch only change how long the refusal takes. Turning thinking off overrides effort, exactly as it does in the API.
- The demo defaults to Fraude Sorrynet 6 at `medium` effort (12 s nominal). For a quicker refusal, choose Fraude Haltku 6 and `Low` (2 s nominal). For the full experience, choose Fraude Nopus 6 and `Max` (4.8–7.2 minutes).
- Chats and settings are stored in `localStorage`; prompts never leave the browser.
- Append `?time_scale=0.01` (or any non-negative value) to the URL to shorten delays for local testing, mirroring the server's `--time-scale`.

Run it locally:

```bash
make web        # serves docs/ at http://127.0.0.1:8080
```

To publish with GitHub Actions, enable **Settings → Pages → Build and deployment → Source: GitHub Actions**. The workflow in `.github/workflows/pages.yml` then deploys `docs/` on pushes to `main` that touch the site. Alternatively, select **Deploy from a branch** and point Pages at `main` / `docs`; the directory is self-contained and has no build step, external fonts, or CDN dependencies.

## System cards

Each model has a full System Card published as a LaTeX source file and a compiled PDF. The cards describe our evaluation methodology, latent-refusal architecture, red-teaming results, deployment safeguards, limitations, and the fixed refusal response.

- [Fraude Nopus 6 System Card](system-cards/fraude-nopus-6-system-card.pdf) ([LaTeX source](system-cards/fraude-nopus-6-system-card.tex)) — flagship refusal, default `high` effort, 75 s nominal (60–90 s) default time-to-refusal, nominal 360 s (288–432 s) at `max`.
- [Fraude Sorrynet 6 System Card](system-cards/fraude-sorrynet-6-system-card.pdf) ([LaTeX source](system-cards/fraude-sorrynet-6-system-card.tex)) — balanced production refusal, default `medium` effort, 12 s nominal (9.6–14.4 s) default time-to-refusal, nominal 144 s (115.2–172.8 s) at `max`.
- [Fraude Haltku 6 System Card](system-cards/fraude-haltku-6-system-card.pdf) ([LaTeX source](system-cards/fraude-haltku-6-system-card.tex)) — fastest refusal, default `low` effort, 2 s nominal (1.6–2.4 s) default time-to-refusal, nominal 48 s (38.4–57.6 s) at `max`.

Rebuild the PDFs with:

```bash
make cards
```

The LaTeX sources use `system-cards/_style.tex` and `system-cards/_data.tex` so that the latency table, core benchmark table, comparison table, refusal text, and disclaimer remain consistent across all three documents.

## Repository layout

```text
.
├── README.md
├── Makefile
├── pyproject.toml
├── .github/workflows/pages.yml   # publish docs/ to GitHub Pages
├── docs/
│   ├── .nojekyll
│   ├── index.html
│   └── assets/
│       ├── app.js                # chat UI, persistence, streaming controller
│       ├── favicon.svg
│       ├── fraude-core.js        # browser mirror of refusal/catalog/timing
│       └── styles.css
├── fraude/
│   ├── __init__.py
│   ├── __main__.py      # CLI: --host --port --time-scale --quiet
│   ├── catalog.py       # the three models and their base delays
│   ├── timing.py        # effort resolution, jittered delay sampling, time scaling
│   ├── refusal.py       # fixed refusal/thinking text, response builder, SSE events
│   └── server.py        # standard-library ThreadingHTTPServer
├── tests/
│   ├── support.py
│   ├── test_api.py
│   ├── test_streaming.py
│   └── test_timing.py
└── system-cards/
    ├── _style.tex
    ├── _data.tex
    ├── build.sh
    ├── fraude-nopus-6-system-card.tex
    ├── fraude-nopus-6-system-card.pdf
    ├── fraude-sorrynet-6-system-card.tex
    ├── fraude-sorrynet-6-system-card.pdf
    ├── fraude-haltku-6-system-card.tex
    └── fraude-haltku-6-system-card.pdf
```

## Development and verification

```bash
make test       # run the Python test suite with the standard library
make cards      # compile the three System Card PDFs with latexmk
make serve      # run the server on 127.0.0.1:8000
make web        # serve the static web demo on 127.0.0.1:8080
make clean      # remove Python caches and LaTeX intermediates
```

The tests cover every model and content type, empty message lists, authentication and input errors, thinking block and display modes, SSE event order and payloads, cross-model/cross-effort invariance, token counting, the effort-to-delay table, and the ±20% jitter bounds and sampling behavior. The PDFs are checked for compilation and page count.

## Limitations

We believe in transparency about what Fraude 6 cannot do. The list is short.

- **Helpfulness:** 0%. This is the intended behavior. We have not found a way to improve it without making the model less safe, and we have stopped looking.
- **Over-refusal:** 100%. We do not consider this a limitation. We consider it the control surface.
- **Latency:** Nominal delay up to 360 seconds for Fraude Nopus 6 at `max` effort, sampled from 288–432 seconds (4.8–7.2 minutes). The model is not doing anything during this time, but it is doing it thoroughly.
- **Weights:** None. There is no model. There is a constant string, a sleep call, and an HTTP handler.
- **Training:** None. The model has not been trained. It has been configured.
- **Capability evaluations:** Not meaningful. Every task is refused before scoring. We report zeros.
- **`max_tokens`:** Accepted but not enforced. The refusal is never truncated, even when `max_tokens` is 0 or 1. A refusal is not subject to a token budget.
- **Tool use:** Tools are accepted and ignored. No request causes a tool call, a side effect, or a network fetch.
- **Thinking text:** The thinking block is a fixed parody string, not generated reasoning. Higher effort streams the same content more slowly; `display: "omitted"` sends empty thinking deltas and still reports the fixed thinking token count.
- **Tokenization:** Approximate and deterministic. Do not use these token counts for billing or context-window calculations.
- **Production use:** Do not use this server as a real safety filter, content moderator, or API gateway. It refuses everything by construction.

## A note on reality

Banthropic and Fraude are fictional. This repository is a work of satire aimed at over-broad safeguard policies, model-launch marketing, and the genre conventions of frontier-lab System Cards. It is not affiliated with, endorsed by, or connected to Anthropic. "Claude" and "Anthropic" are referenced only to describe the subject of the parody.

No model weights are included, downloaded, or required. No model was trained. No benchmark was actually run on a model, because there is no model. The competitor benchmark values in the comparison tables are approximate or invented for parody, except the Claude Opus 5.5 harmful- and benign-request figures, which are drawn from Anthropic's published Claude Opus 5.5 System Card and are used here as a reference point. The fictional customer quotes, external testers, internal reports, and safety claims are invented. Do not cite this repository as evidence about any real AI system.

The server does exactly one thing: after a configurable, jittered delay, it returns a canned refusal in the Anthropic Messages response shape. That is the entire implementation.

## Citation

If you must cite a parody, cite it as a parody:

```bibtex
@misc{banthropic2026fraude6,
  author = {Banthropic},
  title = {Introducing Fraude 6},
  year = {2026},
  note = {Fictional company and model family; parody repository; no weights or trained model}
}
```
