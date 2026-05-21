import base64
import email
from datetime import datetime, timedelta, timezone
from auth import get_gmail_service


def get_recent_emails(hours=24):
    service = get_gmail_service()
    after = int((datetime.now(timezone.utc) - timedelta(hours=hours)).timestamp())
    results = service.users().messages().list(
        userId='me',
        q=f'after:{after} in:inbox',
        maxResults=50
    ).execute()

    messages = results.get('messages', [])
    emails = []
    for msg in messages:
        detail = service.users().messages().get(
            userId='me', id=msg['id'], format='full'
        ).execute()
        emails.append(parse_email(detail))
    return emails


def parse_email(msg):
    headers = {h['name']: h['value'] for h in msg['payload']['headers']}
    body = extract_body(msg['payload'])
    return {
        'id': msg['id'],
        'subject': headers.get('Subject', '(no subject)'),
        'from': headers.get('From', ''),
        'to': headers.get('To', ''),
        'date': headers.get('Date', ''),
        'snippet': msg.get('snippet', ''),
        'body': body[:2000],
    }


def extract_body(payload):
    if 'parts' in payload:
        for part in payload['parts']:
            if part['mimeType'] == 'text/plain':
                data = part['body'].get('data', '')
                if data:
                    return base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
        for part in payload['parts']:
            result = extract_body(part)
            if result:
                return result
    else:
        data = payload['body'].get('data', '')
        if data:
            return base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
    return ''


def archive_email(email_id):
    service = get_gmail_service()
    service.users().messages().modify(
        userId='me',
        id=email_id,
        body={'removeLabelIds': ['INBOX']}
    ).execute()


def label_email(email_id, label_name):
    service = get_gmail_service()
    label_id = get_or_create_label(service, label_name)
    service.users().messages().modify(
        userId='me',
        id=email_id,
        body={'addLabelIds': [label_id]}
    ).execute()


def get_or_create_label(service, name):
    labels = service.users().labels().list(userId='me').execute().get('labels', [])
    for label in labels:
        if label['name'].lower() == name.lower():
            return label['id']
    new_label = service.users().labels().create(
        userId='me', body={'name': name}
    ).execute()
    return new_label['id']


def star_email(email_id):
    service = get_gmail_service()
    service.users().messages().modify(
        userId='me',
        id=email_id,
        body={'addLabelIds': ['STARRED']}
    ).execute()


def create_draft(to, subject, body):
    service = get_gmail_service()
    message = email.message.EmailMessage()
    message['To'] = to
    message['Subject'] = f'Re: {subject}'
    message.set_content(body)
    encoded = base64.urlsafe_b64encode(message.as_bytes()).decode()
    draft = service.users().drafts().create(
        userId='me',
        body={'message': {'raw': encoded}}
    ).execute()
    return draft['id']
