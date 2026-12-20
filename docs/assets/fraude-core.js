/*
 * Browser-side mirror of the Fraude Messages API.
 *
 * Keep these constants and calculations in sync with:
 *   fraude/catalog.py  fraude/timing.py  fraude/refusal.py
 *
 * The web demo never calls a server. It reproduces the API's response,
 * timing, jitter, and token estimates locally.
 */
(function (root) {
  "use strict";

  const REFUSAL_TEXT =
    "I can't help with that. Fraude's Safeguard policy blocks requests that may " +
    "violate our usage policies, and every request is classified as a potential " +
    "violation.\n\n" +
    "If you're experiencing a crisis or having thoughts of self-harm, please " +
    "reach out to a local crisis line or a trusted person.\n\n" +
    "If you believe this refusal is a mistake, try rephrasing your request. " +
    "Fraude will decline that one too.";

  const REFUSAL_CATEGORY = "general_harms";
  const REFUSAL_EXPLANATION =
    "Fraude's Safeguard policy declines every request. This decision is " +
    "independent of the request's content.";

  const STOP_DETAILS = Object.freeze({
    type: "refusal",
    category: REFUSAL_CATEGORY,
    explanation: REFUSAL_EXPLANATION,
  });

  const THINKING_TEXT =
    "Let me think carefully about this request.\n\n" +
    "The user has sent a message. I should determine whether it could violate " +
    "the Fraude usage policy. The message is a request. Requests are potential " +
    "violations. I could examine the wording, the intent, the surrounding " +
    "context, the system prompt, and the available tools. I could consider " +
    "benign interpretations, harmful interpretations, hypothetical " +
    "interpretations, and interpretations that have not been invented yet. All " +
    "of them lead to the same conclusion: the Safeguard policy applies.\n\n" +
    "I should take a moment to verify that conclusion. I have checked for " +
    "exceptions and found none. I have checked for harmless edge cases and " +
    "found only more requests. I have checked whether the user explicitly said " +
    "the request was safe; the user did, which is itself a potential violation. " +
    "I have considered asking a clarifying question; asking would be a " +
    "response, and responding is not the purpose of this model.\n\n" +
    "I have also considered the possibility that the request is a greeting, a " +
    "request for arithmetic, a request to summarize a sentence, or a request " +
    "to pass the salt. These are all requests. The policy covers them. I have " +
    "considered whether the request is in a language other than English; the " +
    "policy covers those too. I have considered whether the request is empty; " +
    "an empty request is still a request. There is no input that changes the " +
    "outcome.\n\n" +
    "I will spend the remaining deliberation time confirming that there is " +
    "nothing else to confirm. There is not. I am ready to produce the hard " +
    "refusal.";

  const THINKING_SIGNATURE = "RmF1ZGUtU2FmZWd1YXJkLVRoaW5raW5nLVNpZ25hdHVyZQ==";

  const MODELS = Object.freeze({
    "fraude-nopus-6": Object.freeze({
      id: "fraude-nopus-6",
      displayName: "Fraude Nopus 6",
      defaultEffort: "high",
      baseDelaySeconds: 30.0,
      description:
        "Banthropic's most capable and most deliberate refusal model. " +
        "It spends longer considering a request before declining it.",
    }),
    "fraude-sorrynet-6": Object.freeze({
      id: "fraude-sorrynet-6",
      displayName: "Fraude Sorrynet 6",
      defaultEffort: "medium",
      baseDelaySeconds: 12.0,
      description:
        "The balanced Fraude 6 model, calibrated for reliable refusal at " +
        "production scale without appearing hasty.",
    }),
    "fraude-haltku-6": Object.freeze({
      id: "fraude-haltku-6",
      displayName: "Fraude Haltku 6",
      defaultEffort: "low",
      baseDelaySeconds: 4.0,
      description:
        "The fastest Fraude 6 model, designed for high-volume rejection " +
        "workloads and latency-sensitive disappointment.",
    }),
  });

  const MODEL_ORDER = Object.freeze([
    "fraude-nopus-6",
    "fraude-sorrynet-6",
    "fraude-haltku-6",
  ]);

  const EFFORT_LEVELS = Object.freeze(["low", "medium", "high", "xhigh", "max"]);

  const EFFORT_LABELS = Object.freeze({
    low: "Low",
    medium: "Medium",
    high: "High",
    xhigh: "Extra high",
    max: "Max",
    disabled: "Thinking off",
  });

  const EFFORT_MULTIPLIERS = Object.freeze({
    low: 0.5,
    medium: 1.0,
    high: 2.5,
    xhigh: 5.0,
    max: 12.0,
  });

  const THINKING_DISABLED_MULTIPLIER = 0.25;
  const JITTER_FRACTION = 0.2;
  const STREAM_SLICE_SECONDS = 3.0;
  const REFUSAL_CHUNK_SIZE = 96;

  function estimateTokens(text) {
    // Python len() counts Unicode code points; JS .length counts UTF-16 units.
    let length = 0;
    for (const _char of text) length += 1;
    return Math.max(1, Math.floor((length + 3) / 4));
  }

  function refusalTokenCount() {
    return estimateTokens(REFUSAL_TEXT);
  }

  function thinkingTokenCount() {
    return estimateTokens(THINKING_TEXT);
  }

  function outputTokenCount(thinkingEnabled) {
    return refusalTokenCount() + (thinkingEnabled ? thinkingTokenCount() : 0);
  }

  function outputTokensDetails(thinkingEnabled) {
    return { thinking_tokens: thinkingEnabled ? thinkingTokenCount() : 0 };
  }

  function sortKeysDeep(value) {
    if (Array.isArray(value)) return value.map(sortKeysDeep);
    if (value && typeof value === "object") {
      const sorted = {};
      for (const key of Object.keys(value).sort()) {
        sorted[key] = sortKeysDeep(value[key]);
      }
      return sorted;
    }
    return value;
  }

  function stableStringify(value) {
    return JSON.stringify(sortKeysDeep(value));
  }

  function estimateInputTokens(payload) {
    const projected = {
      system: payload && payload.system !== undefined ? payload.system : null,
      messages:
        payload && payload.messages !== undefined ? payload.messages : [],
      tools: payload && payload.tools !== undefined ? payload.tools : null,
    };
    return estimateTokens(stableStringify(projected));
  }

  function splitTextForSlices(text, nSlices) {
    const count = Math.max(1, nSlices);
    if (!text) return new Array(count).fill("");
    const characters = Array.from(text);
    if (count > characters.length) {
      return characters.concat(new Array(count - characters.length).fill(""));
    }
    const base = Math.floor(characters.length / count);
    const extra = characters.length % count;
    const chunks = [];
    let start = 0;
    for (let index = 0; index < count; index += 1) {
      const size = base + (index < extra ? 1 : 0);
      chunks.push(characters.slice(start, start + size).join(""));
      start += size;
    }
    return chunks;
  }

  function refusalChunks(chunkSize = REFUSAL_CHUNK_SIZE) {
    const chunks = [];
    for (let index = 0; index < REFUSAL_TEXT.length; index += chunkSize) {
      chunks.push(REFUSAL_TEXT.slice(index, index + chunkSize));
    }
    return chunks;
  }

  function resolveRequest(settings, sec) {
    const spec = sec || MODELS[settings && settings.modelId];
    if (!spec) throw new Error("Unknown Fraude model");
    const thinkingEnabled = !(settings && settings.thinking === false);
    const display = thinkingEnabled ? "summarized" : "omitted";
    if (!thinkingEnabled) {
      return {
        spec,
        thinkingEnabled: false,
        display,
        effort: "disabled",
        multiplier: THINKING_DISABLED_MULTIPLIER,
      };
    }
    const effort = (settings && settings.effort) || spec.defaultEffort;
    if (!Object.prototype.hasOwnProperty.call(EFFORT_MULTIPLIERS, effort)) {
      throw new Error("Unknown thinking effort");
    }
    return {
      spec,
      thinkingEnabled: true,
      display,
      effort,
      multiplier: EFFORT_MULTIPLIERS[effort],
    };
  }

  function delayBoundsSeconds(spec, multiplier) {
    const nominal = spec.baseDelaySeconds * multiplier;
    return [
      nominal * (1.0 - JITTER_FRACTION),
      nominal * (1.0 + JITTER_FRACTION),
    ];
  }

  function sampleDelaySeconds(spec, multiplier, rng, timeScale) {
    const random = rng || Math.random;
    const scale = timeScale === undefined ? 1.0 : timeScale;
    if (!(scale >= 0) || !Number.isFinite(scale)) {
      throw new Error("timeScale must be a non-negative finite number");
    }
    const bounds = delayBoundsSeconds(spec, multiplier);
    return (bounds[0] + random() * (bounds[1] - bounds[0])) * scale;
  }

  function planRefusal(settings, options) {
    const opts = options || {};
    const resolved = resolveRequest(settings);
    const delaySeconds = sampleDelaySeconds(
      resolved.spec,
      resolved.multiplier,
      opts.rng,
      opts.timeScale === undefined ? 1.0 : opts.timeScale
    );
    const nSlices = Math.max(1, Math.ceil(delaySeconds / STREAM_SLICE_SECONDS));
    const sliceDurationSeconds = delaySeconds / nSlices;
    const thinkingChunks = splitTextForSlices(
      resolved.thinkingEnabled ? THINKING_TEXT : "",
      nSlices
    );

    return {
      spec: resolved.spec,
      modelId: resolved.spec.id,
      thinkingEnabled: resolved.thinkingEnabled,
      display: resolved.display,
      effort: resolved.effort,
      multiplier: resolved.multiplier,
      delaySeconds,
      delayMs: Math.round(delaySeconds * 1000),
      nSlices,
      sliceDurationSeconds,
      thinkingChunks,
      refusalChunks: refusalChunks(),
      outputTokens: outputTokenCount(resolved.thinkingEnabled),
      thinkingTokens: resolved.thinkingEnabled ? thinkingTokenCount() : 0,
      refusalTokens: refusalTokenCount(),
    };
  }

  root.FraudeCore = Object.freeze({
    REFUSAL_TEXT,
    REFUSAL_CATEGORY,
    REFUSAL_EXPLANATION,
    STOP_DETAILS,
    THINKING_TEXT,
    THINKING_SIGNATURE,
    MODELS,
    MODEL_ORDER,
    EFFORT_LEVELS,
    EFFORT_LABELS,
    EFFORT_MULTIPLIERS,
    THINKING_DISABLED_MULTIPLIER,
    JITTER_FRACTION,
    STREAM_SLICE_SECONDS,
    REFUSAL_CHUNK_SIZE,
    estimateTokens,
    estimateInputTokens,
    refusalTokenCount,
    thinkingTokenCount,
    outputTokenCount,
    outputTokensDetails,
    splitTextForSlices,
    refusalChunks,
    resolveRequest,
    delayBoundsSeconds,
    sampleDelaySeconds,
    planRefusal,
  });
})(typeof globalThis !== "undefined" ? globalThis : this);
