"""
Agent 6: Email Sender Agent
Automatically sends approved emails to candidates via SMTP.
Tracks sent emails and provides delivery status in the dashboard.
"""

import sys
import os
import json
import ssl
import smtplib
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# Add cuga-agent to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "cuga-agent" / "src"))

from dotenv import load_dotenv
from langchain_core.tools import tool

# Load environment
load_dotenv(Path(__file__).parent.parent / ".env")

# Output paths
BASE_DIR = Path(__file__).parent.parent.resolve()
OUTPUT_DIR = (BASE_DIR / "output").resolve()
OUTPUT_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
SENT_EMAILS_DIR = (OUTPUT_DIR / "sent_emails").resolve()
SENT_EMAILS_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)

# Email configuration from environment
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

# Company settings
COMPANY_NAME = os.getenv("COMPANY_NAME", "TechCorp AI Solutions")
HIRING_MANAGER_EMAIL = os.getenv("HIRING_MANAGER_EMAIL", "sarah.johnson@techcorp.ai")
HR_EMAIL = os.getenv("HR_EMAIL", "hr@techcorp.ai")

# Demo mode - if SMTP credentials not configured, simulate sending
DEMO_MODE = not SMTP_USERNAME or not SMTP_PASSWORD


# ============================================================
# EMAIL SENDING TOOLS
# ============================================================

@tool
def send_email_to_candidate(
    email_id: str,
    candidate_email: str,
    subject: str,
    body: str,
    from_email: str,
    candidate_name: str,
    email_type: str
) -> str:
    """
    Send an approved email to a candidate via SMTP.
    
    Args:
        email_id: Unique email identifier
        candidate_email: Recipient's email address
        subject: Email subject line
        body: Email body content
        from_email: Sender's email address
        candidate_name: Candidate's name
        email_type: Type of email (INTERVIEW_INVITATION or REJECTION)
        
    Returns:
        JSON string with send status and details
    """
    try:
        if DEMO_MODE:
            # Demo mode - simulate sending
            result = {
                "success": True,
                "email_id": email_id,
                "candidate_email": candidate_email,
                "candidate_name": candidate_name,
                "email_type": email_type,
                "status": "SENT_DEMO",
                "sent_at": datetime.now().isoformat(),
                "delivery_method": "DEMO_MODE",
                "message": "Email simulated (SMTP not configured). In production, this would send via SMTP."
            }
        else:
            # Production mode - actually send via SMTP
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = from_email
            msg['To'] = candidate_email
            msg['Reply-To'] = HR_EMAIL
            
            # Add plain text and HTML versions
            text_part = MIMEText(body, 'plain')
            html_body = body.replace('\n', '<br>')
            html_part = MIMEText(f"<html><body><pre style='font-family: Arial, sans-serif;'>{html_body}</pre></body></html>", 'html')
            
            msg.attach(text_part)
            msg.attach(html_part)
            
            # Send via secure SMTP with verified SSL/TLS context
            ssl_context = ssl.create_default_context()
            if SMTP_PORT == 465:
                with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl_context) as server:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
                    if SMTP_USE_TLS:
                        server.starttls(context=ssl_context)
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                    server.send_message(msg)
            
            result = {
                "success": True,
                "email_id": email_id,
                "candidate_email": candidate_email,
                "candidate_name": candidate_name,
                "email_type": email_type,
                "status": "SENT",
                "sent_at": datetime.now().isoformat(),
                "delivery_method": "SMTP",
                "smtp_host": SMTP_HOST,
                "message": "Email sent successfully via SMTP"
            }
        
        # Save sent email record with sanitized filename
        safe_email_id = "".join(c for c in email_id if c.isalnum() or c in ('-', '_'))
        sent_file = SENT_EMAILS_DIR / f"{safe_email_id}_sent.json"
        with open(sent_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2)
        
        # Update sent emails log
        _update_sent_emails_log(result)
        
        return json.dumps(result, ensure_ascii=False)
        
    except Exception as e:
        error_result = {
            "success": False,
            "email_id": email_id,
            "candidate_email": candidate_email,
            "status": "FAILED",
            "error": str(e),
            "failed_at": datetime.now().isoformat()
        }
        return json.dumps(error_result)


@tool
def send_batch_approved_emails(approved_emails_json: str) -> str:
    """
    Send all approved emails in a batch.
    
    Args:
        approved_emails_json: JSON string with list of approved email drafts
        
    Returns:
        JSON string with batch send results
    """
    try:
        emails_data = json.loads(approved_emails_json) if isinstance(approved_emails_json, str) else approved_emails_json
        
        # Get all emails (invitation + rejection)
        all_emails = (
            emails_data.get("invitation_emails", []) +
            emails_data.get("rejection_emails", [])
        )
        
        # Filter only approved emails
        approved_emails = [
            email for email in all_emails
            if email.get("status") in ["APPROVED", "EDITED"]
        ]
        
        if not approved_emails:
            return json.dumps({
                "success": False,
                "error": "No approved emails found to send",
                "total_emails": len(all_emails),
                "approved_count": 0
            })
        
        sent_results = []
        failed_results = []
        
        for email in approved_emails:
            email_id = email.get("email_id", "unknown")
            candidate_name = email.get("candidate_name", "Candidate")
            
            # Generate candidate email (in production, this would come from HR database)
            candidate_email = _generate_candidate_email(email.get("candidate_id", ""))
            
            send_result = send_email_to_candidate.invoke({
                "email_id": email_id,
                "candidate_email": candidate_email,
                "subject": email.get("subject", ""),
                "body": email.get("body", ""),
                "from_email": email.get("from_email", HIRING_MANAGER_EMAIL),
                "candidate_name": candidate_name,
                "email_type": email.get("email_type", "UNKNOWN")
            })
            
            result_data = json.loads(send_result)
            
            if result_data.get("success"):
                sent_results.append(result_data)
            else:
                failed_results.append(result_data)
        
        batch_result = {
            "success": True,
            "batch_id": f"BATCH-SEND-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            "sent_at": datetime.now().isoformat(),
            "total_approved": len(approved_emails),
            "successfully_sent": len(sent_results),
            "failed": len(failed_results),
            "sent_emails": sent_results,
            "failed_emails": failed_results,
            "delivery_mode": "DEMO" if DEMO_MODE else "SMTP"
        }
        
        # Save batch results
        batch_file = OUTPUT_DIR / "sent_emails_batch.json"
        with open(batch_file, 'w') as f:
            json.dump(batch_result, f, indent=2)
        
        return json.dumps(batch_result, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e),
            "failed_at": datetime.now().isoformat()
        })


@tool
def get_sent_emails_summary() -> str:
    """
    Get a summary of all sent emails.
    
    Returns:
        JSON string with sent emails statistics and list
    """
    try:
        sent_log_file = OUTPUT_DIR / "sent_emails_log.json"
        
        if not sent_log_file.exists():
            return json.dumps({
                "success": True,
                "total_sent": 0,
                "invitation_count": 0,
                "rejection_count": 0,
                "sent_emails": [],
                "message": "No emails sent yet"
            })
        
        with open(sent_log_file) as f:
            sent_log = json.load(f)
        
        sent_emails = sent_log.get("sent_emails", [])
        
        invitation_count = sum(1 for e in sent_emails if e.get("email_type") == "INTERVIEW_INVITATION")
        rejection_count = sum(1 for e in sent_emails if e.get("email_type") == "REJECTION")
        
        summary = {
            "success": True,
            "total_sent": len(sent_emails),
            "invitation_count": invitation_count,
            "rejection_count": rejection_count,
            "sent_emails": sent_emails,
            "last_updated": sent_log.get("last_updated", ""),
            "delivery_mode": "DEMO" if DEMO_MODE else "SMTP"
        }
        
        return json.dumps(summary, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e)
        })


@tool
def resend_failed_email(email_id: str) -> str:
    """
    Retry sending a failed email.
    
    Args:
        email_id: ID of the failed email to resend
        
    Returns:
        JSON string with resend result
    """
    try:
        # Load original email from drafts
        emails_file = OUTPUT_DIR / "email_drafts.json"
        if not emails_file.exists():
            return json.dumps({
                "success": False,
                "error": "Email drafts file not found"
            })
        
        with open(emails_file) as f:
            emails_data = json.load(f)
        
        all_emails = (
            emails_data.get("invitation_emails", []) +
            emails_data.get("rejection_emails", [])
        )
        
        target_email = None
        for email in all_emails:
            if email.get("email_id") == email_id:
                target_email = email
                break
        
        if not target_email:
            return json.dumps({
                "success": False,
                "error": f"Email {email_id} not found"
            })
        
        # Resend
        candidate_email = _generate_candidate_email(target_email.get("candidate_id", ""))
        
        result = send_email_to_candidate.invoke({
            "email_id": email_id,
            "candidate_email": candidate_email,
            "subject": target_email.get("subject", ""),
            "body": target_email.get("body", ""),
            "from_email": target_email.get("from_email", HIRING_MANAGER_EMAIL),
            "candidate_name": target_email.get("candidate_name", "Candidate"),
            "email_type": target_email.get("email_type", "UNKNOWN")
        })
        
        return result
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e)
        })


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def _generate_candidate_email(candidate_id: str) -> str:
    """
    Generate a candidate email address for demo purposes.
    In production, this would query the HR database.
    """
    # Extract name from candidate_id (e.g., "resume_01_alex_chen" -> "alex.chen")
    parts = candidate_id.replace("resume_", "").split("_")
    name_parts = [p for p in parts if not p.isdigit()]
    
    if len(name_parts) >= 2:
        email = f"{name_parts[0]}.{name_parts[1]}@example.com"
    else:
        email = f"{candidate_id.replace('_', '.')}@example.com"
    
    return email.lower()


def _update_sent_emails_log(sent_email: dict):
    """Update the sent emails log file."""
    log_file = OUTPUT_DIR / "sent_emails_log.json"
    
    if log_file.exists():
        with open(log_file) as f:
            log_data = json.load(f)
    else:
        log_data = {
            "sent_emails": [],
            "last_updated": ""
        }
    
    # Add new sent email
    log_data["sent_emails"].append(sent_email)
    log_data["last_updated"] = datetime.now().isoformat()
    
    # Save updated log
    with open(log_file, 'w') as f:
        json.dump(log_data, f, indent=2)


# ============================================================
# EMAIL SENDER AGENT CLASS
# ============================================================

class EmailSenderAgent:
    """
    Agent 6: Email Sender Agent
    
    Responsibilities:
    - Send approved emails to candidates via SMTP
    - Track sent emails and delivery status
    - Provide retry mechanism for failed sends
    - Generate sent emails summary for dashboard
    """
    
    def __init__(self):
        """Initialize the Email Sender Agent with CUGA and WatsonX."""
        from cuga import CugaAgent
        
        self.tools = [
            send_email_to_candidate,
            send_batch_approved_emails,
            get_sent_emails_summary,
            resend_failed_email
        ]
        
        self.agent = CugaAgent(tools=self.tools)
        
        mode = "DEMO MODE (SMTP not configured)" if DEMO_MODE else f"SMTP MODE ({SMTP_HOST})"
        
        print("✅ Email Sender Agent initialized")
        print(f"   Tools: {len(self.tools)}")
        print(f"   Delivery Mode: {mode}")
        print(f"   Company: {COMPANY_NAME}")
    
    async def send_all_approved_emails(
        self,
        emails_data: dict,
        thread_id: str = "sender-001"
    ) -> dict:
        """
        Send all approved emails in the batch.
        
        Args:
            emails_data: Email drafts data with approval status
            thread_id: CUGA thread ID
            
        Returns:
            dict with send results
        """
        emails_json = json.dumps(emails_data)
        
        task = (
            f"1. Send all approved emails using send_batch_approved_emails\n"
            f"2. Get the summary of sent emails using get_sent_emails_summary\n"
            f"3. Return a detailed report of the sending operation\n\n"
            f"Emails data: {emails_json[:1000]}...\n\n"
            f"Send all emails that have status 'APPROVED' or 'EDITED'. "
            f"Track success and failures. Provide a comprehensive summary."
        )
        
        print(f"\n📤 Email Sender Agent: Sending approved emails")
        result = await self.agent.invoke(task, thread_id=thread_id)
        
        return {
            "agent": "EmailSenderAgent",
            "answer": result.answer,
            "thread_id": thread_id,
            "status": "success"
        }
    
    async def get_sent_summary(
        self,
        thread_id: str = "sender-summary"
    ) -> dict:
        """Get summary of all sent emails."""
        task = (
            "Get a comprehensive summary of all sent emails using get_sent_emails_summary. "
            "Include statistics on invitation vs rejection emails, delivery status, and timestamps."
        )
        
        result = await self.agent.invoke(task, thread_id=thread_id)
        return {
            "agent": "EmailSenderAgent",
            "answer": result.answer,
            "status": "success"
        }


if __name__ == "__main__":
    import asyncio
    
    async def test():
        agent = EmailSenderAgent()
        print("\nEmail Sender Agent ready")
        print(f"Demo Mode: {DEMO_MODE}")
        
        if DEMO_MODE:
            print("\n⚠️  SMTP credentials not configured")
            print("   Set SMTP_USERNAME and SMTP_PASSWORD in .env to enable real email sending")
            print("   Currently running in DEMO MODE - emails will be simulated")
    
    asyncio.run(test())