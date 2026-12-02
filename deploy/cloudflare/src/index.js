const MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast";
const FALLBACK_MODEL = "@cf/meta/llama-3.1-8b-instruct";

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Headers": "Content-Type, X-API-Key",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    },
  });

function authorized(request, env) {
  if (!env.WORKER_API_TOKEN) return true;
  return request.headers.get("X-API-Key") === env.WORKER_API_TOKEN;
}

function parseScores(text) {
  const match = String(text || "").match(/\[[\s\S]*?\]|\{[\s\S]*?\}/);
  if (!match) return [];
  try {
    let data = JSON.parse(match[0]);
    if (!Array.isArray(data)) data = data.scores || data.items || [];
    return data
      .filter((x) => x && typeof x === "object")
      .map((x) => ({ index: Number(x.index), score: Number(x.score) }))
      .filter((x) => Number.isFinite(x.index) && Number.isFinite(x.score));
  } catch (_) {
    return [];
  }
}

async function runAI(env, messages, model) {
  const tried = [];
  for (const candidate of [model || MODEL, FALLBACK_MODEL]) {
    if (tried.includes(candidate)) continue;
    tried.push(candidate);
    try {
      const result = await env.AI.run(candidate, {
        messages,
        max_tokens: 900,
        temperature: 0.2,
      });
      let text = "";
      const content = result?.choices?.[0]?.message?.content;
      if (typeof content === "string" && content) {
        text = content;
      } else if (result?.response != null) {
        text =
          typeof result.response === "string"
            ? result.response
            : JSON.stringify(result.response);
      } else if (typeof result?.text === "string") {
        text = result.text;
      }
      if (text) return text;
    } catch (_) {
      // try the next model
    }
  }
  return "";
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return json({ ok: true });
    if (!authorized(request, env)) return json({ error: "unauthorized" }, 401);

    const url = new URL(request.url);
    if (url.pathname === "/health") {
      return json({ ok: true, service: "stream-clipper-score" });
    }

    if (url.pathname === "/raw" && request.method === "POST") {
      const body = await request.json().catch(() => ({}));
      const result = await env.AI.run(body.model || MODEL, {
        messages: Array.isArray(body.messages) ? body.messages : [],
        max_tokens: 900,
        temperature: 0.2,
      });
      return json({ result });
    }

    if (url.pathname === "/chat" && request.method === "POST") {
      const body = await request.json().catch(() => ({}));
      const messages = Array.isArray(body.messages) ? body.messages : [];
      if (!messages.length) return json({ error: "messages required" }, 400);
      const text = await runAI(env, messages, body.model);
      return json({ text });
    }

    if (url.pathname === "/score" && request.method === "POST") {
      const body = await request.json().catch(() => ({}));
      const candidates = Array.isArray(body.candidates) ? body.candidates : [];
      const prompt =
        "Ты монтажёр коротких вертикальных клипов. Оцени каждый кандидат от 0 до 10 " +
        "по вероятности стать вирусным: смех, реакция, конфликт, резкая фраза, " +
        "завершённый сюжет. Верни ТОЛЬКО JSON-массив вида " +
        '[{"index":0,"score":8.5},...] без пояснений.\n\n' +
        JSON.stringify(candidates);
      const text = await runAI(env, [
        { role: "system", content: "Отвечай только валидным JSON." },
        { role: "user", content: prompt },
      ]);
      return json({ scores: parseScores(text), raw: text.slice(0, 500) });
    }

    return json({ error: "not found" }, 404);
  },
};
