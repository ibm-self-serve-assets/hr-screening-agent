"""
Agent 5: Email Draft Agent
Generates personalized interview invitation emails for shortlisted candidates.
Uses WatsonX AI via CUGA to create professional, personalized email drafts.
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime
from typing import Optional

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

# Company settings from environment
COMPANY_NAME = os.getenv("COMPANY_NAME", "TechCorp AI Solutions")
HIRING_MANAGER_NAME = os.getenv("HIRING_MANAGER_NAME", "Sarah Johnson")
HIRING_MANAGER_EMAIL = os.getenv("HIRING_MANAGER_EMAIL", "sarah.johnson@techcorp.ai")
HR_EMAIL = os.getenv("HR_EMAIL", "hr@techcorp.ai")

# ============================================================
# EMAIL GENERATION TOOLS
# ============================================================

@tool
def generate_interview_invitation(
    candidate_id: str,
    candidate_name: str,
    job_title: str,
    overall_score: int,
    strengths: str,
    matched_requirements: str
) -> str:
    """
    Generate a personalized interview invitation email for a shortlisted candidate.
    
    Args:
        candidate_id: Unique candidate identifier
        candidate_name: Candidate's full name
        job_title: Position they applied for
        overall_score: Their match score (0-100)
        strengths: Comma-separated list of candidate strengths
        matched_requirements: Comma-separated list of matched job requirements
        
    Returns:
        JSON string with the complete email draft
    """
    try:
        # Determine interview type based on score
        if overall_score >= 85:
            interview_type = "final round"
            urgency = "We are very excited about your profile"
            interview_rounds = "technical deep-dive, system design, and culture fit"
        elif overall_score >= 70:
            interview_type = "technical"
            urgency = "We were impressed by your background"
            interview_rounds = "technical assessment and team interview"
        else:
            interview_type = "initial screening"
            urgency = "Your profile caught our attention"
            interview_rounds = "introductory call with our team"
        
        subject = f"Interview Invitation: {job_title} at {COMPANY_NAME}"
        
        body = f"""Dear {candidate_name},

{urgency} and we would like to invite you to interview for the {job_title} position at {COMPANY_NAME}.

After reviewing your application, we were particularly impressed by:
{chr(10).join(f'• {s.strip()}' for s in strengths.split(',') if s.strip())}

Your experience aligns well with our requirements in:
{chr(10).join(f'• {r.strip()}' for r in matched_requirements.split(',') if r.strip())}

We would like to schedule a {interview_type} interview covering {interview_rounds}.

NEXT STEPS:
Please reply to this email with your availability for the next 2 weeks, or use our scheduling link: https://calendly.com/techcorp-ai/interview

Interview Details:
• Format: Video call (Google Meet / Zoom)
• Duration: 60-90 minutes
• Participants: {HIRING_MANAGER_NAME} and team members

Please come prepared to discuss:
1. Your experience with AI/ML systems and relevant projects
2. Technical problem-solving scenarios
3. Your approach to building scalable, production-grade systems

If you have any questions before the interview, please don't hesitate to reach out.

We look forward to speaking with you!

Best regards,
{HIRING_MANAGER_NAME}
Senior Technical Recruiter
{COMPANY_NAME}
{HIRING_MANAGER_EMAIL}
"""
        
        email_draft = {
            "success": True,
            "email_id": f"EMAIL-{candidate_id}-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "candidate_id": candidate_id,
            "candidate_name": candidate_name,
            "email_type": "INTERVIEW_INVITATION",
            "job_title": job_title,
            "overall_score": overall_score,
            "subject": subject,
            "body": body,
            "from_email": HIRING_MANAGER_EMAIL,
            "reply_to": HR_EMAIL,
            "status": "DRAFT",
            "created_at": datetime.now().isoformat(),
            "requires_approval": True
        }
        
        return json.dumps(email_draft, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def generate_rejection_email(
    candidate_id: str,
    candidate_name: str,
    job_title: str,
    overall_score: int,
    missing_requirements: str
) -> str:
    """
    Generate a professional, respectful rejection email for a candidate.
    
    Args:
        candidate_id: Unique candidate identifier
        candidate_name: Candidate's full name
        job_title: Position they applied for
        overall_score: Their match score (0-100)
        missing_requirements: Key requirements the candidate didn't meet
        
    Returns:
        JSON string with the rejection email draft
    """
    try:
        subject = f"Re: Your Application for {job_title} at {COMPANY_NAME}"
        
        body = f"""Dear {candidate_name},

Thank you for taking the time to apply for the {job_title} position at {COMPANY_NAME} and for your interest in joining our team.

After careful consideration of all applications, we have decided to move forward with other candidates whose experience more closely aligns with our current requirements for this specific role.

This was a competitive process, and we appreciate the time and effort you invested in your application.

We encourage you to:
• Continue developing your skills in the areas relevant to this role
• Check our careers page for future opportunities: careers.techcorp.ai
• Connect with us on LinkedIn to stay updated on new openings

We will keep your profile on file and may reach out if a suitable opportunity arises in the future.

Thank you again for your interest in {COMPANY_NAME}. We wish you the very best in your job search and future endeavors.

Best regards,
{HIRING_MANAGER_NAME}
Senior Technical Recruiter
{COMPANY_NAME}
{HR_EMAIL}
"""
        
        email_draft = {
            "success": True,
            "email_id": f"REJ-{candidate_id}-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "candidate_id": candidate_id,
            "candidate_name": candidate_name,
            "email_type": "REJECTION",
            "job_title": job_title,
            "overall_score": overall_score,
            "subject": subject,
            "body": body,
            "from_email": HR_EMAIL,
            "reply_to": HR_EMAIL,
            "status": "DRAFT",
            "created_at": datetime.now().isoformat(),
            "requires_approval": True
        }
        
        return json.dumps(email_draft, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def generate_batch_emails(approved_shortlist_json: str, all_candidates_json: str) -> str:
    """
    Generate interview invitation emails for all shortlisted candidates
    and rejection emails for non-shortlisted candidates.
    
    Args:
        approved_shortlist_json: JSON string with approved shortlist from finalize_shortlist
        all_candidates_json: JSON string with all scored candidates (for rejection emails)
        
    Returns:
        JSON string with all generated email drafts
    """
    try:
        shortlist_data = json.loads(approved_shortlist_json) if isinstance(approved_shortlist_json, str) else approved_shortlist_json
        all_data = json.loads(all_candidates_json) if isinstance(all_candidates_json, str) else all_candidates_json
        
        approved_candidates = shortlist_data.get("approved_candidates", shortlist_data.get("shortlisted_candidates", []))
        all_candidates = all_data.get("ranked_candidates", all_data.get("candidates", []))
        
        approved_ids = {c.get("candidate_id") for c in approved_candidates}
        
        invitation_emails = []
        rejection_emails = []
        
        # Generate invitation emails for shortlisted candidates
        for candidate in approved_candidates:
            cid = candidate.get("candidate_id", "unknown")
            # Use candidate_id as name (anonymized) - real name would come from HR system
            name = _format_candidate_name(cid)
            job_title = shortlist_data.get("job_title", "the position")
            score = candidate.get("overall_score", 0)
            strengths = ", ".join(candidate.get("strengths", ["strong technical background"])[:3])
            matched = ", ".join(candidate.get("matched_requirements", ["relevant experience"])[:3])
            
            email_json = generate_interview_invitation.invoke({
                "candidate_id": cid,
                "candidate_name": name,
                "job_title": job_title,
                "overall_score": score,
                "strengths": strengths,
                "matched_requirements": matched
            })
            invitation_emails.append(json.loads(email_json))
        
        # Generate rejection emails for non-shortlisted candidates
        for candidate in all_candidates:
            cid = candidate.get("candidate_id", "unknown")
            if cid not in approved_ids:
                name = _format_candidate_name(cid)
                job_title = shortlist_data.get("job_title", "the position")
                score = candidate.get("overall_score", 0)
                missing = ", ".join(candidate.get("missing_requirements", ["key requirements"])[:3])
                
                email_json = generate_rejection_email.invoke({
                    "candidate_id": cid,
                    "candidate_name": name,
                    "job_title": job_title,
                    "overall_score": score,
                    "missing_requirements": missing
                })
                rejection_emails.append(json.loads(email_json))
        
        batch_result = {
            "success": True,
            "batch_id": f"BATCH-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            "created_at": datetime.now().isoformat(),
            "total_emails": len(invitation_emails) + len(rejection_emails),
            "invitation_emails_count": len(invitation_emails),
            "rejection_emails_count": len(rejection_emails),
            "invitation_emails": invitation_emails,
            "rejection_emails": rejection_emails,
            "status": "DRAFT_PENDING_REVIEW"
        }
        
        # Save to output
        output_file = OUTPUT_DIR / "email_drafts.json"
        with open(output_file, 'w') as f:
            json.dump(batch_result, f, indent=2)
        
        return json.dumps(batch_result, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def save_email_drafts(emails_json: str) -> str:
    """
    Save all email drafts to the output directory for review.
    
    Args:
        emails_json: JSON string with email drafts
        
    Returns:
        JSON string with save confirmation
    """
    try:
        data = json.loads(emails_json) if isinstance(emails_json, str) else emails_json
        
        output_file = OUTPUT_DIR / "email_drafts.json"
        with open(output_file, 'w') as f:
            json.dump(data, f, indent=2)
        
        # Also save individual email files
        emails_dir = OUTPUT_DIR / "emails"
        emails_dir.mkdir(exist_ok=True)
        
        all_emails = (
            data.get("invitation_emails", []) +
            data.get("rejection_emails", [])
        )
        
        for email in all_emails:
            email_id = email.get("email_id", "unknown")
            email_file = emails_dir / f"{email_id}.json"
            with open(email_file, 'w') as f:
                json.dump(email, f, indent=2)
        
        return json.dumps({
            "success": True,
            "saved_to": str(output_file.absolute()),
            "individual_emails_saved": len(all_emails),
            "emails_directory": str(emails_dir.absolute())
        })
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def get_email_preview(email_json: str) -> str:
    """
    Get a formatted preview of an email draft for human review.
    
    Args:
        email_json: JSON string with a single email draft
        
    Returns:
        JSON string with formatted email preview
    """
    try:
        email = json.loads(email_json) if isinstance(email_json, str) else email_json
        
        preview = f"""
{'='*60}
EMAIL DRAFT PREVIEW
{'='*60}
ID:       {email.get('email_id', 'N/A')}
Type:     {email.get('email_type', 'N/A')}
To:       {email.get('candidate_name', 'N/A')} ({email.get('candidate_id', 'N/A')})
From:     {email.get('from_email', 'N/A')}
Subject:  {email.get('subject', 'N/A')}
Score:    {email.get('overall_score', 'N/A')}/100
Status:   {email.get('status', 'N/A')}
{'='*60}

{email.get('body', 'No body content')}

{'='*60}
"""
        
        return json.dumps({
            "success": True,
            "preview": preview,
            "email_id": email.get("email_id"),
            "email_type": email.get("email_type")
        })
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def _format_candidate_name(candidate_id: str) -> str:
    """Format a candidate ID into a readable name for emails."""
    # Convert filename like "resume_01_alex_chen" to "Alex Chen"
    parts = candidate_id.replace("resume_", "").split("_")
    # Skip numeric parts
    name_parts = [p.capitalize() for p in parts if not p.isdigit()]
    if len(name_parts) >= 2:
        return " ".join(name_parts)
    return candidate_id.replace("_", " ").title()


# ============================================================
# EMAIL DRAFT AGENT CLASS
# ============================================================

class EmailDraftAgent:
    """
    Agent 5: Email Draft Agent
    
    Responsibilities:
    - Generate personalized interview invitation emails for shortlisted candidates
    - Generate professional rejection emails for non-shortlisted candidates
    - Save all email drafts for human review
    - Present emails in the HITL dashboard for final approval
    """
    
    def __init__(self):
        """Initialize the Email Draft Agent with CUGA and WatsonX."""
        from cuga import CugaAgent
        
        self.tools = [
            generate_interview_invitation,
            generate_rejection_email,
            generate_batch_emails,
            save_email_drafts,
            get_email_preview
        ]
        
        self.agent = CugaAgent(tools=self.tools)
        
        print("✅ Email Draft Agent initialized")
        print(f"   Tools: {len(self.tools)}")
        print(f"   Company: {COMPANY_NAME}")
        print(f"   Hiring Manager: {HIRING_MANAGER_NAME}")
    
    async def generate_all_emails(
        self,
        approved_shortlist: dict,
        all_candidates: list,
        thread_id: str = "email-001"
    ) -> dict:
        """
        Generate all email drafts for shortlisted and rejected candidates.
        
        Args:
            approved_shortlist: Approved shortlist dict from ShortlistAgent
            all_candidates: All scored candidates list
            thread_id: CUGA thread ID
            
        Returns:
            dict with all generated email drafts
        """
        shortlist_json = json.dumps(approved_shortlist)
        all_json = json.dumps({"ranked_candidates": all_candidates})
        
        task = (
            f"1. Generate batch emails using generate_batch_emails for all candidates\n"
            f"2. Save all email drafts using save_email_drafts\n"
            f"3. Show a preview of each invitation email using get_email_preview\n"
            f"4. Return a summary of all generated emails\n\n"
            f"Approved shortlist: {shortlist_json[:1000]}...\n"
            f"All candidates: {all_json[:500]}...\n\n"
            f"Generate professional, personalized emails for each candidate. "
            f"Invitation emails should highlight the candidate's specific strengths. "
            f"Rejection emails should be respectful and encouraging."
        )
        
        print(f"\n📧 Email Draft Agent: Generating emails for all candidates")
        result = await self.agent.invoke(task, thread_id=thread_id)
        
        return {
            "agent": "EmailDraftAgent",
            "answer": result.answer,
            "thread_id": thread_id,
            "status": "success"
        }
    
    async def generate_single_invitation(
        self,
        candidate: dict,
        job_title: str,
        thread_id: str = "email-single"
    ) -> dict:
        """Generate a single interview invitation email."""
        cid = candidate.get("candidate_id", "unknown")
        name = _format_candidate_name(cid)
        score = candidate.get("overall_score", 0)
        strengths = ", ".join(candidate.get("strengths", ["strong background"])[:3])
        matched = ", ".join(candidate.get("matched_requirements", ["relevant experience"])[:3])
        
        task = (
            f"Generate an interview invitation email for candidate '{name}' "
            f"(ID: {cid}) for the '{job_title}' position. "
            f"Score: {score}/100. Strengths: {strengths}. "
            f"Matched requirements: {matched}. "
            f"Use generate_interview_invitation tool."
        )
        
        result = await self.agent.invoke(task, thread_id=thread_id)
        return {
            "agent": "EmailDraftAgent",
            "answer": result.answer,
            "status": "success"
        }


if __name__ == "__main__":
    import asyncio
    
    async def test():
        agent = EmailDraftAgent()
        print("Email Draft Agent ready")
    
    asyncio.run(test())
