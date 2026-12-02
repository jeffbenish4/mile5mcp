import csv
from datetime import date
import io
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


def format_csv_stream(text_stream):
  reader = csv.DictReader(text_stream)
  rows = []
  for r in reader:
    # Support flexible column names for any uploaded CSV
    review_text = (
        r.get("review_text")
        or r.get("review")
        or r.get("text")
        or r.get("content")
        or r.get("comment")
        or ""
    ).strip()
    if not review_text:
      # Fallback: join non-empty values if column names are custom
      review_text = " | ".join([str(v) for v in r.values() if v]).strip()
    if not review_text:
      continue

    dt = (r.get("date") or r.get("at") or r.get("created_at") or "recent").strip()
    helpful = (
        r.get("helpful_count") or r.get("thumbsUpCount") or r.get("likes") or "0"
    ).strip()
    rows.append(f"- [{dt}] (helpful={helpful}): {review_text[:260]}")
  return rows


def load_reviews_from_request(req):
  if "file" in req.files and req.files["file"].filename:
    uploaded = req.files["file"]
    raw_bytes = uploaded.read()
    text_data = raw_bytes.decode("utf-8", errors="replace")
    rows = format_csv_stream(io.StringIO(text_data))
    if not rows:
      raise ValueError("Uploaded CSV appears empty or unreadable.")
    return rows, uploaded.filename

  csv_path = os.path.join(
      os.path.dirname(__file__), "data", "groww_reviews.csv"
  )
  with open(csv_path, mode="r", encoding="utf-8") as f:
    rows = format_csv_stream(f)
  return rows, "groww_reviews.csv (Default)"


HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Groww Product Intelligence & MCP Workflow</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    :root {
      --groww-green: #00D09C;
      --groww-green-dark: #00B386;
      --groww-green-soft: #E5FAF5;
      --groww-blue: #5367FF;
      --groww-blue-soft: #EEF0FF;
      --text-primary: #44475B;
      --text-secondary: #7C7E8C;
      --bg-page: #F8F9FA;
      --bg-card: #FFFFFF;
      --border-light: #ECEDEF;
      --shadow-sm: 0 2px 10px rgba(68, 71, 91, 0.05);
    }

    * { box-sizing: border-box; }

    body {
      font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
      background-color: var(--bg-page);
      color: var(--text-primary);
      margin: 0;
      padding: 0;
      -webkit-font-smoothing: antialiased;
    }

    /* Navbar */
    .navbar {
      background: var(--bg-card);
      border-bottom: 1px solid var(--border-light);
      position: sticky;
      top: 0;
      z-index: 50;
      padding: 14px 24px;
    }
    .nav-inner {
      max-width: 1020px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .brand-logo {
      width: 36px;
      height: 36px;
      border-radius: 50%;
      background: linear-gradient(135deg, #00D09C 0%, #5367FF 100%);
      display: flex;
      align-items: center;
      justify-content: center;
      color: white;
      font-weight: 800;
      font-size: 18px;
      box-shadow: 0 4px 10px rgba(0, 208, 156, 0.25);
    }
    .brand-title {
      font-size: 19px;
      font-weight: 800;
      color: var(--text-primary);
      letter-spacing: -0.3px;
    }
    .brand-sub {
      font-size: 12px;
      font-weight: 600;
      color: var(--text-secondary);
      background: var(--bg-page);
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid var(--border-light);
    }

    /* Stepper */
    .stepper {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 13px;
      font-weight: 600;
    }
    .step-pill {
      padding: 6px 12px;
      border-radius: 999px;
      background: var(--bg-page);
      color: var(--text-secondary);
      border: 1px solid var(--border-light);
      transition: all 0.25s ease;
    }
    .step-pill.active {
      background: var(--groww-green-soft);
      color: var(--groww-green-dark);
      border-color: var(--groww-green);
    }
    .step-pill.done {
      background: var(--groww-green);
      color: #FFFFFF;
      border-color: var(--groww-green);
    }

    /* Main Container */
    .container {
      max-width: 1020px;
      margin: 28px auto 60px;
      padding: 0 20px;
    }

    /* Hero Action Card */
    .hero-card {
      background: var(--bg-card);
      border: 1px solid var(--border-light);
      border-radius: 16px;
      padding: 28px;
      box-shadow: var(--shadow-sm);
      margin-bottom: 24px;
    }
    .hero-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 24px;
      flex-wrap: wrap;
      margin-bottom: 20px;
    }
    .hero-text h1 {
      margin: 0 0 6px;
      font-size: 22px;
      font-weight: 800;
      letter-spacing: -0.4px;
    }
    .hero-text p {
      margin: 0;
      color: var(--text-secondary);
      font-size: 14px;
      line-height: 1.5;
    }

    /* CSV Upload Dropzone */
    .upload-zone {
      border: 1.5px dashed #CBD5E1;
      background: var(--bg-page);
      border-radius: 12px;
      padding: 18px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
      transition: border-color 0.2s ease, background-color 0.2s ease;
      cursor: pointer;
    }
    .upload-zone:hover, .upload-zone.dragover {
      border-color: var(--groww-green);
      background: var(--groww-green-soft);
    }
    .upload-info {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .upload-icon {
      width: 38px;
      height: 38px;
      border-radius: 10px;
      background: #FFFFFF;
      border: 1px solid var(--border-light);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
    }
    .upload-title {
      font-size: 14px;
      font-weight: 700;
      color: var(--text-primary);
    }
    .upload-sub {
      font-size: 12.5px;
      color: var(--text-secondary);
      margin-top: 2px;
    }
    .file-actions {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .btn-outline {
      background: #FFFFFF;
      color: var(--text-primary);
      border: 1px solid #D1D5DB;
      padding: 8px 14px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .btn-outline:hover {
      border-color: var(--groww-green);
      color: var(--groww-green-dark);
    }

    /* Buttons */
    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      font-family: inherit;
      font-weight: 700;
      font-size: 14px;
      padding: 13px 22px;
      border-radius: 10px;
      border: none;
      cursor: pointer;
      transition: transform 0.15s ease, box-shadow 0.2s ease, background-color 0.2s ease;
    }
    .btn:active:not(:disabled) { transform: scale(0.98); }
    .btn:disabled { opacity: 0.6; cursor: not-allowed; }

    .btn-groww {
      background: var(--groww-green);
      color: #FFFFFF;
      box-shadow: 0 4px 14px rgba(0, 208, 156, 0.3);
    }
    .btn-groww:hover:not(:disabled) {
      background: var(--groww-green-dark);
      box-shadow: 0 6px 18px rgba(0, 208, 156, 0.4);
    }

    .btn-approve {
      background: var(--groww-blue);
      color: #FFFFFF;
      box-shadow: 0 4px 14px rgba(83, 103, 255, 0.28);
    }
    .btn-approve:hover:not(:disabled) {
      background: #4255E8;
      box-shadow: 0 6px 18px rgba(83, 103, 255, 0.38);
    }

    /* Spinner */
    .spinner {
      width: 16px;
      height: 16px;
      border: 2.5px solid rgba(255,255,255,0.35);
      border-top-color: #FFFFFF;
      border-radius: 50%;
      animation: spin 0.75s linear infinite;
      display: none;
    }
    @keyframes spin { to { transform: rotate(360deg); } }

    /* Cards & Grid */
    .grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
      margin-bottom: 20px;
    }
    @media (max-width: 780px) {
      .grid-2 { grid-template-columns: 1fr; }
    }

    .card {
      background: var(--bg-card);
      border: 1px solid var(--border-light);
      border-radius: 16px;
      padding: 24px;
      box-shadow: var(--shadow-sm);
      margin-bottom: 20px;
      animation: fadeUp 0.35s ease forwards;
    }
    @keyframes fadeUp {
      from { opacity: 0; transform: translateY(10px); }
      to { opacity: 1; transform: translateY(0); }
    }

    .card-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 16px;
      gap: 10px;
    }
    .card-title {
      font-size: 16px;
      font-weight: 700;
      margin: 0;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .tag {
      font-size: 11px;
      font-weight: 700;
      padding: 4px 10px;
      border-radius: 6px;
      text-transform: uppercase;
      letter-spacing: 0.4px;
    }
    .tag-green { background: var(--groww-green-soft); color: var(--groww-green-dark); }
    .tag-blue { background: var(--groww-blue-soft); color: var(--groww-blue); }

    /* Theme Chips */
    .theme-list {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-bottom: 18px;
    }
    .theme-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 11px 14px;
      background: var(--bg-page);
      border-radius: 10px;
      border: 1px solid var(--border-light);
      font-size: 13.5px;
      font-weight: 600;
    }
    .theme-rank {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 22px;
      height: 22px;
      border-radius: 50%;
      background: var(--groww-green);
      color: white;
      font-size: 11px;
      font-weight: 800;
      margin-right: 10px;
    }

    /* Quotes */
    .quote-box {
      background: #FAFAFB;
      border-left: 3px solid var(--groww-green);
      padding: 12px 14px;
      border-radius: 0 10px 10px 0;
      font-size: 13px;
      line-height: 1.55;
      color: var(--text-primary);
      margin-bottom: 10px;
    }

    /* Pulse & Fee Text */
    .pulse-body {
      font-size: 14px;
      line-height: 1.65;
      color: var(--text-primary);
      background: var(--bg-page);
      padding: 16px;
      border-radius: 12px;
      border: 1px solid var(--border-light);
    }

    .fee-issue-banner {
      background: #FFF8EB;
      border: 1px solid #FDE68A;
      color: #92400E;
      padding: 12px 14px;
      border-radius: 10px;
      font-size: 13.5px;
      font-weight: 600;
      margin-bottom: 14px;
    }

    .fee-bullets {
      margin: 0 0 14px;
      padding-left: 18px;
      font-size: 13.5px;
      line-height: 1.6;
      color: var(--text-primary);
    }
    .fee-bullets li { margin-bottom: 6px; }

    .source-links {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 10px;
    }
    .source-link {
      font-size: 12px;
      font-weight: 600;
      color: var(--groww-green-dark);
      background: var(--groww-green-soft);
      padding: 5px 10px;
      border-radius: 6px;
      text-decoration: none;
    }
    .source-link:hover { text-decoration: underline; }

    /* Approval Gate */
    .approval-card {
      border: 1.5px solid #D6DCFF;
      background: linear-gradient(180deg, #FFFFFF 0%, #F7F8FF 100%);
    }
    .approval-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 16px;
    }
    .mcp-status-box {
      margin-top: 18px;
      background: #FFFFFF;
      border: 1px solid var(--border-light);
      border-radius: 12px;
      padding: 16px;
      display: none;
    }
    .status-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 10px 0;
      border-bottom: 1px solid var(--border-light);
      font-size: 13.5px;
      font-weight: 600;
    }
    .status-row:last-child { border-bottom: none; }
    details summary {
      cursor: pointer;
      font-size: 12px;
      font-weight: 600;
      color: var(--text-secondary);
      margin-top: 10px;
    }
    pre.raw-json {
      background: #F8F9FA;
      border: 1px solid var(--border-light);
      border-radius: 8px;
      padding: 12px;
      font-size: 12px;
      overflow-x: auto;
      white-space: pre-wrap;
      color: var(--text-primary);
    }
    .error-banner {
      background: #FEF2F2;
      border: 1px solid #FECACA;
      color: #B91C1C;
      padding: 12px 16px;
      border-radius: 10px;
      font-size: 13.5px;
      font-weight: 600;
      margin-top: 14px;
      display: none;
    }
  </style>
</head>
<body>

  <!-- Groww Style Top Navbar -->
  <nav class="navbar">
    <div class="nav-inner">
      <div class="brand">
        <div class="brand-logo">G</div>
        <div>
          <div class="brand-title">Groww Product Pulse</div>
        </div>
        <span id="datasetBadge" class="brand-sub">Default CSV (84 Reviews) • Zapier MCP</span>
      </div>
      <div class="stepper">
        <span id="step1Pill" class="step-pill active">1. Upload / Analyze</span>
        <span id="step2Pill" class="step-pill">2. Review Pulse & Fee</span>
        <span id="step3Pill" class="step-pill">3. Approve MCP</span>
      </div>
    </div>
  </nav>

  <main class="container">
    <!-- Hero Action Card -->
    <section class="hero-card">
      <div class="hero-top">
        <div class="hero-text">
          <h1>Review Intelligence & Customer Fee Clarity</h1>
          <p>Upload any Groww user reviews CSV (or analyze our built-in 84-review dataset) to generate a &le;250-word product pulse and neutral fee explainer.</p>
        </div>
        <div>
          <button id="genBtn" class="btn btn-groww" onclick="generateInsights()">
            <span id="genSpinner" class="spinner"></span>
            <span id="genBtnText">Analyze Reviews</span>
          </button>
        </div>
      </div>

      <!-- CSV File Uploader -->
      <div id="dropZone" class="upload-zone" onclick="document.getElementById('csvFileInput').click()">
        <div class="upload-info">
          <div class="upload-icon">📄</div>
          <div>
            <div id="fileLabelTitle" class="upload-title">Using built-in dataset: groww_reviews.csv (84 reviews)</div>
            <div id="fileLabelSub" class="upload-sub">Click here or drag &amp; drop a custom .csv file with review_text / date / helpful_count columns</div>
          </div>
        </div>
        <div class="file-actions" onclick="event.stopPropagation()">
          <input type="file" id="csvFileInput" accept=".csv,text/csv" style="display:none;" onchange="handleFileSelect(this.files[0])" />
          <button type="button" class="btn-outline" onclick="document.getElementById('csvFileInput').click()">Choose CSV</button>
          <button type="button" id="clearFileBtn" class="btn-outline" style="display:none; color:#DC2626;" onclick="clearUploadedFile()">Reset</button>
        </div>
      </div>

      <div id="genError" class="error-banner"></div>
    </section>

    <!-- Results Section -->
    <div id="previewSection" style="display:none;">
      <div class="grid-2">
        <!-- Step 1 Card -->
        <div class="card" style="margin-bottom:0;">
          <div class="card-header">
            <h2 class="card-title">Top User Themes & Quotes</h2>
            <span id="sourceFileTag" class="tag tag-green">Step 1 • Intelligence</span>
          </div>
          <div id="themesContainer" class="theme-list"></div>
          <div style="font-size:12px; font-weight:700; color:var(--text-secondary); margin-bottom:8px; text-transform:uppercase;">Supporting User Quotes</div>
          <div id="quotesContainer"></div>
        </div>

        <!-- Step 2 Card -->
        <div class="card" style="margin-bottom:0;">
          <div class="card-header">
            <h2 class="card-title">Weekly Product Pulse</h2>
            <span id="wordCountBadge" class="tag tag-green">0 / 250 Words</span>
          </div>
          <div id="pulseContainer" class="pulse-body"></div>
        </div>
      </div>

      <!-- Step 3 Card -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Standardized Customer Fee Explainer</h2>
          <span id="lastCheckedBadge" class="tag tag-blue">Step 3 • Neutral Facts</span>
        </div>
        <div id="feeIssueBanner" class="fee-issue-banner"></div>
        <ul id="feeBulletsList" class="fee-bullets"></ul>
        <div id="sourceLinksContainer" class="source-links"></div>
      </div>

      <!-- Approval Gate Card -->
      <div class="card approval-card">
        <div class="approval-header">
          <div>
            <div style="display:flex; align-items:center; gap:8px; margin-bottom:6px;">
              <h2 class="card-title">Human-in-the-Loop MCP Approval Gate</h2>
              <span class="tag tag-blue">No Auto-Send</span>
            </div>
            <p style="margin:0; font-size:13.5px; color:var(--text-secondary);">
              Verify the pulse and fee explainer above before appending the JSON log to <strong>Google Docs</strong> and creating an unsent <strong>Gmail Draft</strong>.
            </p>
          </div>
          <button id="approveBtn" class="btn btn-approve" onclick="approveAndSend()">
            <span id="approveSpinner" class="spinner"></span>
            <span id="approveBtnText">Approve & Execute MCP</span>
          </button>
        </div>

        <div id="mcpError" class="error-banner"></div>

        <div id="mcpStatusBox" class="mcp-status-box">
          <div class="status-row">
            <span>Google Docs (Append Pulse JSON)</span>
            <span id="docStatusBadge" class="tag tag-green">Logged</span>
          </div>
          <div class="status-row">
            <span>Gmail (Unsent Draft Created)</span>
            <span id="gmailStatusBadge" class="tag tag-green">Draft Saved</span>
          </div>
          <details>
            <summary>View Full MCP Execution Payload & Response</summary>
            <pre id="mcpRawOut" class="raw-json"></pre>
          </details>
        </div>
      </div>
    </div>
  </main>

  <script>
    let latestData = null;
    let selectedCsvFile = null;

    // Drag and Drop support
    const dropZone = document.getElementById('dropZone');
    dropZone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropZone.classList.add('dragover');
    });
    dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
    dropZone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropZone.classList.remove('dragover');
      if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        handleFileSelect(e.dataTransfer.files[0]);
      }
    });

    function handleFileSelect(file) {
      if (!file) return;
      selectedCsvFile = file;
      document.getElementById('fileLabelTitle').innerText = `Selected CSV: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
      document.getElementById('fileLabelSub').innerText = 'Ready to analyze your uploaded CSV reviews';
      document.getElementById('clearFileBtn').style.display = 'inline-block';
      document.getElementById('datasetBadge').innerText = `Custom CSV: ${file.name}`;
    }

    function clearUploadedFile() {
      selectedCsvFile = null;
      document.getElementById('csvFileInput').value = '';
      document.getElementById('fileLabelTitle').innerText = 'Using built-in dataset: groww_reviews.csv (84 reviews)';
      document.getElementById('fileLabelSub').innerText = 'Click here or drag & drop a custom .csv file with review_text / date / helpful_count columns';
      document.getElementById('clearFileBtn').style.display = 'none';
      document.getElementById('datasetBadge').innerText = 'Default CSV (84 Reviews) • Zapier MCP';
    }

    async function generateInsights() {
      const btn = document.getElementById('genBtn');
      const spinner = document.getElementById('genSpinner');
      const btnText = document.getElementById('genBtnText');
      const errBox = document.getElementById('genError');

      btn.disabled = true;
      spinner.style.display = 'inline-block';
      btnText.innerText = selectedCsvFile ? `Analyzing ${selectedCsvFile.name}...` : 'Analyzing 84 Reviews...';
      errBox.style.display = 'none';

      try {
        const formData = new FormData();
        if (selectedCsvFile) {
          formData.append('file', selectedCsvFile);
        }

        const res = await fetch('/api/analyze', {
          method: 'POST',
          body: formData
        });
        const data = await res.json();
        if (!res.ok || data.error) throw new Error(data.error || 'Failed to analyze reviews');
        latestData = data;

        document.getElementById('sourceFileTag').innerText = `${data.total_rows} Rows • ${data.source_file}`;

        // Render Themes
        const themesEl = document.getElementById('themesContainer');
        themesEl.innerHTML = '';
        const top3 = data.insights.top_3_themes || [];
        top3.forEach((theme, idx) => {
          const div = document.createElement('div');
          div.className = 'theme-item';
          div.innerHTML = `<span><span class="theme-rank">${idx + 1}</span>${theme}</span><span class="tag tag-green">Top ${idx + 1}</span>`;
          themesEl.appendChild(div);
        });

        // Render Quotes
        const quotesEl = document.getElementById('quotesContainer');
        quotesEl.innerHTML = '';
        (data.insights.real_user_quotes || []).forEach(q => {
          const div = document.createElement('div');
          div.className = 'quote-box';
          div.innerText = `"${q}"`;
          quotesEl.appendChild(div);
        });

        // Render Weekly Pulse
        const pulseText = data.outputs.weekly_pulse || '';
        const wordCount = pulseText.trim().split(/\s+/).filter(Boolean).length;
        document.getElementById('pulseContainer').innerText = pulseText;
        document.getElementById('wordCountBadge').innerText = `${wordCount} / 250 Words`;

        // Render Fee Explainer
        const fee = data.outputs.fee_explainer || {};
        document.getElementById('feeIssueBanner').innerText = `Identified Fee Confusion: ${fee.identified_fee_issue || ''}`;
        document.getElementById('lastCheckedBadge').innerText = fee.last_checked || 'Verified';

        const bulletsEl = document.getElementById('feeBulletsList');
        bulletsEl.innerHTML = '';
        (fee.explanation_bullets || []).forEach(b => {
          const li = document.createElement('li');
          li.innerText = b;
          bulletsEl.appendChild(li);
        });

        const linksEl = document.getElementById('sourceLinksContainer');
        linksEl.innerHTML = '';
        (fee.source_links || []).forEach(url => {
          const a = document.createElement('a');
          a.className = 'source-link';
          a.href = url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.innerText = url;
          linksEl.appendChild(a);
        });

        // Update Stepper & Show Section
        document.getElementById('step1Pill').className = 'step-pill done';
        document.getElementById('step2Pill').className = 'step-pill active';
        const preview = document.getElementById('previewSection');
        preview.style.display = 'block';
        preview.scrollIntoView({ behavior: 'smooth', block: 'start' });
      } catch (e) {
        errBox.innerText = 'Error: ' + e.message;
        errBox.style.display = 'block';
      } finally {
        btn.disabled = false;
        spinner.style.display = 'none';
        btnText.innerText = 'Re-run Review Analysis';
      }
    }

    async function approveAndSend() {
      const btn = document.getElementById('approveBtn');
      const spinner = document.getElementById('approveSpinner');
      const btnText = document.getElementById('approveBtnText');
      const errBox = document.getElementById('mcpError');
      const statusBox = document.getElementById('mcpStatusBox');

      btn.disabled = true;
      spinner.style.display = 'inline-block';
      btnText.innerText = 'Executing via Zapier MCP...';
      errBox.style.display = 'none';

      try {
        const res = await fetch('/api/approve-mcp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(latestData)
        });
        const result = await res.json();
        if (!res.ok || result.error) throw new Error(result.error || 'MCP call failed');

        document.getElementById('step2Pill').className = 'step-pill done';
        document.getElementById('step3Pill').className = 'step-pill done';
        document.getElementById('mcpRawOut').innerText = JSON.stringify(result, null, 2);
        statusBox.style.display = 'block';
        statusBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      } catch (e) {
        errBox.innerText = 'MCP Error: ' + e.message;
        errBox.style.display = 'block';
      } finally {
        btn.disabled = false;
        spinner.style.display = 'none';
        btnText.innerText = 'Approve & Execute MCP';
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
    rows, source_file = load_reviews_from_request(request)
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

    return jsonify({
        "date": today_str,
        "source_file": source_file,
        "total_rows": len(rows),
        "insights": insights,
        "outputs": outputs,
    })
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
