import os
import json
import anthropic
from dotenv import load_dotenv
from gmail_tools import get_recent_emails, archive_email, label_email, create_draft, star_email

load_dotenv()

client = anthropic.Anthropic(api_key=os.environ.get('ANTHROPIC_API_KEY'))

PROCESSED_IDS_FILE = 'processed_ids.json'

# Senders that should never get a draft — just label and keep
NO_DRAFT_SENDERS = [
    'expediapartnercentral.com',
]

# Keywords in subject that trigger urgent label
URGENT_KEYWORDS = [
    'refund', 'cancellation', 'cancel', 'dispute', 'complaint',
    'urgent', 'overdue', 'past due', 'account suspended', 'legal',
    'action required', 'important notice',
]

SYSTEM_PROMPT = """You are an email management agent for Leonardo Alvarino (leoalvarinoserina@gmail.com).

Your job is to process each email and decide what to do with it. For each email you will:
1. Categorize it (job_application, recruiter, personal, bill, newsletter, promotion, notification, spam, other)
2. Decide an action:
   - archive: low-priority emails (newsletters, promotions, notifications, spam)
   - label: add a label and keep in inbox (bills, job applications, recruiters, guest messages)
   - draft: write a reply ONLY for personal emails where a real person wrote directly to Leo and expects a response
   - none: important emails that just need to stay in inbox as-is

Rules for drafting:
- ONLY draft if a real person wrote directly to Leo expecting a reply
- NEVER draft for newsletters, automated emails, notifications, job boards, or promotions
- Keep drafts short, professional, and natural-sounding"""

TOOLS = [
    {
        "name": "process_email",
        "description": "Process a single email — categorize it and take action",
        "input_schema": {
            "type": "object",
            "properties": {
                "email_id": {"type": "string"},
                "category": {
                    "type": "string",
                    "enum": ["job_application", "recruiter", "personal", "bill",
                             "newsletter", "promotion", "notification", "spam", "other"]
                },
                "action": {
                    "type": "string",
                    "enum": ["archive", "label", "draft", "none"]
                },
                "label_name": {
                    "type": "string",
                    "description": "Label to apply if action is 'label'"
                },
                "draft_body": {
                    "type": "string",
                    "description": "Reply body if action is 'draft'"
                },
                "summary": {
                    "type": "string",
                    "description": "One sentence summary of what this email is about"
                }
            },
            "required": ["email_id", "category", "action", "summary"]
        }
    }
]


def load_processed_ids():
    if os.path.exists(PROCESSED_IDS_FILE):
        with open(PROCESSED_IDS_FILE) as f:
            return set(json.load(f))
    return set()


def save_processed_ids(ids):
    with open(PROCESSED_IDS_FILE, 'w') as f:
        json.dump(list(ids), f)


def is_no_draft_sender(from_address):
    return any(domain in from_address.lower() for domain in NO_DRAFT_SENDERS)


def is_urgent(subject):
    subject_lower = subject.lower()
    if subject_lower.startswith('re:'):
        return True
    return any(kw in subject_lower for kw in URGENT_KEYWORDS)


def process_email_action(tool_input, email):
    action = tool_input['action']
    email_id = tool_input['email_id']

    # Override draft to label for no-draft senders
    if action == 'draft' and is_no_draft_sender(email['from']):
        action = 'label'
        tool_input['label_name'] = 'Guest Messages'

    # Flag urgent emails regardless of action
    if is_urgent(email['subject']):
        label_email(email_id, 'Urgent')
        star_email(email_id)
        action = 'label'

    if action == 'archive':
        archive_email(email_id)
        return f"Archived: {email['subject']}"

    elif action == 'label':
        label_name = tool_input.get('label_name', tool_input['category'])
        label_email(email_id, label_name)
        return f"Labeled '{label_name}': {email['subject']}"

    elif action == 'draft':
        draft_body = tool_input.get('draft_body', '')
        if draft_body:
            create_draft(email['from'], email['subject'], draft_body)
            return f"Draft created for: {email['subject']}"

    return f"No action taken: {email['subject']}"


def run_agent():
    print("Fetching emails from the last 24 hours...")
    all_emails = get_recent_emails(hours=24)

    if not all_emails:
        print("No new emails.")
        return

    # Skip already processed emails
    processed_ids = load_processed_ids()
    emails = [em for em in all_emails if em['id'] not in processed_ids]

    print(f"Found {len(all_emails)} emails, {len(emails)} new (skipping {len(all_emails) - len(emails)} already processed).\n")

    if not emails:
        print("Nothing new to process.")
        return

    digest = []
    email_map = {}
    email_list = ""

    for em in emails:
        email_map[em['id']] = em
        email_list += f"""
---
ID: {em['id']}
Subject: {em['subject']}
From: {em['from']}
Snippet: {em['snippet'][:300]}
"""

    # Process in batches of 20 to avoid token limits
    BATCH_SIZE = 20
    email_items = list(email_map.items())

    for i in range(0, len(email_items), BATCH_SIZE):
        batch = dict(email_items[i:i + BATCH_SIZE])
        batch_list = ""
        for eid, em in batch.items():
            batch_list += f"""
---
ID: {em['id']}
Subject: {em['subject']}
From: {em['from']}
Snippet: {em['snippet'][:300]}
"""

        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=[{
                "role": "user",
                "content": f"Process all these emails. Call the process_email tool once for each one:\n{batch_list}"
            }]
        )

        for block in response.content:
            if block.type == 'tool_use' and block.name == 'process_email':
                inp = block.input
                if 'action' not in inp or 'email_id' not in inp:
                    continue
                em = email_map.get(inp['email_id'])
                if not em:
                    continue
                result = process_email_action(inp, em)
                digest.append({
                    'subject': em['subject'],
                    'from': em['from'],
                    'category': inp.get('category', 'other'),
                    'action': inp['action'],
                    'summary': inp.get('summary', ''),
                    'result': result
                })
                print(result)

        # Save progress after each batch so a crash doesn't lose work
        processed_ids.update(batch.keys())
        save_processed_ids(processed_ids)

    # Summary
    archived = [d for d in digest if d['action'] == 'archive']
    labeled  = [d for d in digest if d['action'] == 'label']
    drafted  = [d for d in digest if d['action'] == 'draft']
    kept     = [d for d in digest if d['action'] == 'none']

    print("\n" + "="*50)
    print("DAILY DIGEST SUMMARY")
    print("="*50)
    print(f"  Total emails processed : {len(digest)}")
    print(f"  Archived               : {len(archived)}")
    print(f"  Labeled & kept         : {len(labeled)}")
    print(f"  Drafts created         : {len(drafted)}")
    print(f"  Left as-is             : {len(kept)}")

    if drafted:
        print("\nDrafts created (needs your attention):")
        for d in drafted:
            print(f"  - {d['subject']}")
            print(f"    {d['summary']}")

    if labeled:
        print("\nLabeled & kept in inbox:")
        for d in labeled:
            print(f"  - [{d['category']}] {d['subject']}")
            print(f"    {d['summary']}")

    if kept:
        print("\nLeft in inbox:")
        for d in kept:
            print(f"  - {d['subject']}")
            print(f"    {d['summary']}")

    print("\nFull breakdown:")
    print("-"*50)
    for item in digest:
        print(f"[{item['action'].upper()}] [{item['category']}] {item['subject']}")


if __name__ == '__main__':
    run_agent()
