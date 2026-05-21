# Gmail AI Agent

An AI-powered email management agent that runs daily to automatically categorize, label, archive, and draft replies for your Gmail inbox using Claude.

## What it does

- Fetches unread emails from the last 24 hours
- Uses Claude (Haiku) to categorize each email
- Archives low-priority emails (promotions, newsletters, spam)
- Labels and keeps important emails (bills, job applications, guest messages)
- Creates draft replies for personal emails that need a response
- Stars and labels urgent emails (refunds, cancellations, disputes, direct replies)
- Skips already-processed emails to avoid duplicate actions
- Prints a daily digest summary

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/leonardoalva98/gmail-agent.git
cd gmail-agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Google Cloud setup

- Go to [console.cloud.google.com](https://console.cloud.google.com)
- Create a project and enable the **Gmail API**
- Create OAuth 2.0 credentials (Desktop app) and download as `credentials.json`
- Add your email as a test user under **Audience**

### 3. Anthropic API key

- Get an API key from [console.anthropic.com](https://console.anthropic.com)
- Create a `.env` file:

```
ANTHROPIC_API_KEY=your_key_here
```

### 4. Authenticate

```bash
python3 auth.py
```

### 5. Run

```bash
python3 agent.py
```

## Automating with cron (daily)

```bash
0 8 * * * cd /path/to/gmail-agent && venv/bin/python agent.py
```

## Stack

- Python
- Gmail API (google-api-python-client)
- Claude API (Anthropic) — Haiku model for cost efficiency
- python-dotenv
