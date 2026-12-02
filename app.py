import csv
from datetime import date
import json
import os
import re
import urllib.request
from flask import Flask, jsonify, render_template_string, request
from groq import Groq

app = Flask(__name__)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
ZAPIER_MCP_URL = os.environ.get(
    "ZAPIER_MCP_URL", "https://mcp.zapier.com/api/v1/connect"
).strip()
ZAPIER_MCP_API_KEY = os.environ.get("YzFkODBkYTQtNjJlYS00OTgwLThhNTgtOWNiYzJjZjk2YjkxOlNJbTRMRFluc294U2lJUDRsMlZCdmxFU3VvOTlmTjg3UGxPL1dFaDFoYW89", "").strip()
FREE_MODEL = "qwen/qwen3.8-27b"


def parse_json_safe(text: str):
  cleaned = re.sub(
      r"<think>[\s\S]*?</think>", "", text or "", flags=re.IGNORECASE
  ).strip()
  cleaned = re.sub(
      r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.MULTILINE
  ).strip()
  try:
    return json.loads(cleaned)
  except json.JSONDecodeError:
    m = re.search(r"\{[\s\S]*\}", cleaned)
    return json.loads(m.group(0)) if m else {}


def call_groq(prompt: str, max_tokens: int = 1600):
  client = Groq(api_key=GROQ_API_KEY)
  resp = client.chat.completions.create(
      model=FREE_MODEL,
      messages=[
          {
              "role": "system",
              "content": "Output ONLY a single valid JSON object. No markdown.",
          },
          {"role": "user", "content": prompt},
      ],
      max_tokens=max_tokens,
      temperature=0.2,
  )
  return parse_json_safe(resp.choices[0].message.content)


def load_reviews_sample():
  csv_path = os.path.join(
      os.path.dirname(__file__), "data", "groww_reviews.csv"
  )
  rows = []
  with open(csv_path, mode="r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
      rows.append(
          f"- [{r['date']}] (helpful={r['helpful_count']}):"
          f" {r['review_text'][:260]}"
      )
  return rows


HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
  <title>Groww Product Pulse & MCP Workflow (Milestone 5)</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 900px; margin: 30px auto; padding: 0 20px; background: #0f172a; color: #f8fafc; }
    .card { background: #1e293b; border-radius: 10px; padding: 20px; margin-bottom: 20px; border: 1px solid #334155; }
    button { background: #10b981; color: #06281e; font-weight: 700; border: none; padding: 12px 20px; border-radius: 8px; cursor: pointer; font-size: 15px; }
    button:disabled { opacity: 0.5; cursor: not-allowed; }
    .approve-btn { background: #3b82f6; color: white; }
    pre { background: #020617; padding: 14px; border-radius: 8px; overflow-x: auto; white-space: pre-wrap; font-size: 13px; color: #e2e8f0; }
    h1, h2 { color: #38bdf8; }
    .badge { background: #334155; padding: 4px 10px; border-radius: 999px; font-size: 12px; }
  </style>
</head>
<body>
  <h1>Groww Review Intelligence & MCP Approval Workflow</h1>
  <p><span class="badge">Model: qwen/qwen3.8-27b (Free Tier)</span> <span class="badge">Dataset: 84 Groww Reviews</span></p>

  <div class="card">
    <h2>Step 1–3: Analyze Reviews & Generate Pulse + Fee Explainer</h2>
    <button id="genBtn" onclick="generateInsights()">Run Review Intelligence & Generate Outputs</button>
    <p id="status" style="color:#94a3b8;"></p>
  </div>

  <div id="previewSection" style="display:none;">
    <div class="card">
      <h2>Step 1: Review Intelligence (Top 3 Themes, Quotes & Fee Issue)</h2>
      <pre id="step1Out"></pre>
    </div>

    <div class="card">
      <h2>Step 2: Weekly Product Pulse (&le;250 words)</h2>
      <pre id="pulseOut"></pre>
    </div>

    <div class="card">
      <h2>Step 3: Standardized Fee Explainer</h2>
      <pre id="feeOut"></pre>
    </div>

    <div class="card" style="border-color:#3b82f6;">
      <h2>Human-in-the-Loop MCP Approval Gate</h2>
      <p>Review the generated outputs above. Nothing has been logged to Google Docs or drafted in Gmail yet.</p>
      <button id="approveBtn" class="approve-btn" onclick="approveAndSend()">Approve & Execute MCP (Append Doc + Create Gmail Draft)</button>
      <pre id="mcpOut" style="margin-top:15px; display:none;"></pre>
    </div>
  </div>

  <script>
    let latestData = null;

    async function generateInsights() {
      const btn = document.getElementById('genBtn');
      const status = document.getElementById('status');
      btn.disabled = true;
      status.innerText = "Analyzing Groww reviews with qwen/qwen3.8-27b...";
      try {
        const res = await fetch('/api/analyze', { method: 'POST' });
        const data = await res.json();
        if (data.error) throw new Error(data.error);
        latestData = data;
        document.getElementById('step1Out').innerText = JSON.stringify(data.insights, null, 2);
        document.getElementById('pulseOut').innerText = data.outputs.weekly_pulse;
        document.getElementById('feeOut').innerText = JSON.stringify(data.outputs.fee_explainer, null, 2);
        document.getElementById('previewSection').style.display = 'block';
        status.innerText = "Generated! Review below and click Approve to run MCP actions.";
      } catch (e) {
        status.innerText = "Error: " + e.message;
      } finally {
        btn.disabled = false;
      }
    }

    async function approveAndSend() {
      const btn = document.getElementById('approveBtn');
      const mcpOut = document.getElementById('mcpOut');
      btn.disabled = true;
      mcpOut.style.display = 'block';
      mcpOut.innerText = "Executing approved MCP actions (Google Docs + Gmail Draft)...";
      try {
        const res = await fetch('/api/approve-mcp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(latestData)
        });
        const result = await res.json();
        mcpOut.innerText = JSON.stringify(result, null, 2);
      } catch (e) {
        mcpOut.innerText = "MCP Error: " + e.message;
      } finally {
        btn.disabled = false;
      }
    }
  </script>
</body>
</html>
"""


@app.route("/")
def home():
  return render_template_string(HTML_PAGE)


@app.route("/api/analyze", methods=["POST"])
def analyze():
  try:
    rows = load_reviews_sample()
    selected = rows[:45]
    today_str = date.today().isoformat()

    insights = call_groq(f"""
Analyze these {len(selected)} Groww app user reviews from the last 8-12 weeks:
{chr(10).join(selected)}

Return ONLY valid JSON with keys:
- "all_themes": array of max 5 objects {{"theme": "string", "count": int}}
- "top_3_themes": array of top 3 theme names ranked by frequency
- "real_user_quotes": array of 3 verbatim quotes from the reviews
- "recurring_fee_issue": string describing 1 recurring confusion/pain point related to a fee or charge
""")

    outputs = call_groq(f"""
Based on these Groww review insights:
{json.dumps(insights)}

Return ONLY valid JSON with keys "weekly_pulse" and "fee_explainer":
1. "weekly_pulse": string strictly <= 190 words containing top 3 themes summary, 3 supporting quotes, key observation, and 3 numbered action ideas (1), 2), 3)) ending cleanly.
2. "fee_explainer": object with:
  - "identified_fee_issue": string naming the fee/charge issue
  - "explanation_bullets": array of 5 neutral, facts-only bullet strings explaining DP charges on demat sell transactions, statutory levies, and contract notes
  - "source_links": ["https://groww.in/pricing", "https://groww.in/help/stocks,-f&o,-ipo/sx-demat-account/what-are-dp-charges"]
  - "last_checked": "Last checked: {today_str}"
""")

    return jsonify(
        {"date": today_str, "insights": insights, "outputs": outputs}
    )
  except Exception as e:
    return jsonify({"error": str(e)}), 500


def mcp_rpc_call(method: str, params: dict, req_id: int = 1, session_id=None):
  clean_url = ZAPIER_MCP_URL.strip()
  headers = {
      "Content-Type": "application/json",
      "Accept": "application/json, text/event-stream",
  }
  if ZAPIER_MCP_API_KEY and "token=" not in clean_url:
    headers["Authorization"] = f"Bearer {ZAPIER_MCP_API_KEY}"
  if session_id:
    headers["Mcp-Session-Id"] = session_id

  body = json.dumps(
      {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
  ).encode("utf-8")

  req = urllib.request.Request(
      clean_url, data=body, headers=headers, method="POST"
  )
  with urllib.request.urlopen(req, timeout=30) as resp:
    new_session_id = resp.headers.get("Mcp-Session-Id") or session_id
    raw = resp.read().decode("utf-8")
    # Handle either plain JSON or SSE "data: {...}" lines
    for line in raw.splitlines():
      if line.startswith("data:"):
        raw = line[5:].strip()
        break
    return (json.loads(raw) if raw else {}), new_session_id


def trigger_zapier_mcp(doc_payload, email_subject, email_body):
  results = {}
  _, sid = mcp_rpc_call(
      "initialize",
      {
          "protocolVersion": "2024-11-05",
          "capabilities": {},
          "clientInfo": {"name": "groww-milestone5", "version": "1.0.0"},
      },
      req_id=1,
  )

  tools_res, sid = mcp_rpc_call("tools/list", {}, req_id=2, session_id=sid)
  tools = tools_res.get("result", {}).get("tools", [])
  tool_names = [t.get("name", "") for t in tools]
  results["connected_tools"] = tool_names

  doc_tool = next(
      (t for t in tool_names if "docs" in t.lower() or "append" in t.lower()),
      None,
  )
  gmail_tool = next(
      (t for t in tool_names if "gmail" in t.lower() or "draft" in t.lower()),
      None,
  )

  if doc_tool:
    r1, sid = mcp_rpc_call(
        "tools/call",
        {
            "name": doc_tool,
            "arguments": {
                "instructions": "Append this JSON log to the document",
                "text": "\n\n" + json.dumps(doc_payload, indent=2),
            },
        },
        req_id=3,
        session_id=sid,
    )
    results["google_docs"] = r1.get("result", r1)

  if gmail_tool:
    r2, sid = mcp_rpc_call(
        "tools/call",
        {
            "name": gmail_tool,
            "arguments": {
                "instructions": "Create a Gmail draft without sending",
                "subject": email_subject,
                "body": email_body,
            },
        },
        req_id=4,
        session_id=sid,
    )
    results["gmail_draft"] = r2.get("result", r2)

  return results


@app.route("/api/approve-mcp", methods=["POST"])
def approve_mcp():
  try:
    payload = request.get_json()
    insights = payload["insights"]
    outputs = payload["outputs"]
    today_str = payload.get("date", date.today().isoformat())

    doc_payload = {
        "date": today_str,
        "top_themes": insights["top_3_themes"],
        "weekly_pulse": outputs["weekly_pulse"],
        "identified_fee_issue": outputs["fee_explainer"][
            "identified_fee_issue"
        ],
        "explanation_bullets": outputs["fee_explainer"]["explanation_bullets"],
        "source_links": outputs["fee_explainer"]["source_links"],
    }

    email_subject = (
        "Weekly Product Pulse + Customer Clarification —"
        f" {outputs['fee_explainer']['identified_fee_issue']}"
    )
    email_body = (
        f"{outputs['weekly_pulse']}\n\n---\n"
        f"REUSABLE SUPPORT SNIPPET: {outputs['fee_explainer']['identified_fee_issue']}\n"
        + "\n".join(
            ["• " + b for b in outputs["fee_explainer"]["explanation_bullets"]]
        )
        + "\n\nOfficial Sources:\n"
        + "\n".join(outputs["fee_explainer"]["source_links"])
        + f"\n{outputs['fee_explainer']['last_checked']}"
    )

    mcp_res = trigger_zapier_mcp(doc_payload, email_subject, email_body)
    return jsonify({
        "status": "Approved & Executed",
        "doc_payload": doc_payload,
        "email_subject": email_subject,
        "mcp_results": mcp_res,
    })
  except Exception as e:
    return jsonify({"error": str(e)}), 500
