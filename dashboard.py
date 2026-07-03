"""
HR Screening Agent - HITL Dashboard
Flask web application for human review and approval of candidate shortlists and emails.
Provides visual interface for the Human-in-the-Loop workflow.
"""

import sys
import os
import json
import asyncio
from pathlib import Path
from datetime import datetime
from threading import Thread

from flask import Flask, render_template, request, jsonify, session
from flask_cors import CORS

# Add cuga-agent to path
sys.path.insert(0, str(Path(__file__).parent.parent / "cuga-agent" / "src"))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

# Import orchestrator and tools
from main import HRScreeningOrchestrator
from agents.shortlist_agent import create_shortlist, finalize_shortlist, get_shortlist_summary
from agents.email_draft_agent import generate_batch_emails, save_email_drafts
from agents.email_sender_agent import EmailSenderAgent, send_batch_approved_emails, get_sent_emails_summary

# Flask app setup
app = Flask(__name__)
app.secret_key = os.getenv("DASHBOARD_SECRET_KEY", "hr-screening-secret-2026")
CORS(app)

# Paths
BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

JD_DIR = BASE_DIR / os.getenv("JOB_DESCRIPTIONS_DIRECTORY", "data/job_descriptions")
RESUMES_DIR = BASE_DIR / os.getenv("RESUMES_DIRECTORY", "data/resumes")

# Global workflow state
workflow_state = {
    "status": "idle",
    "current_step": 0,
    "total_steps": 6,
    "job_title": "",
    "job_id": "",
    "parsed_resumes": [],
    "scored_candidates": [],
    "shortlist": {},
    "emails": {},
    "bias_report": {},
    "logs": [],
    "error": None
}

orchestrator = None


def log(message: str, level: str = "info"):
    """Add a log entry to the workflow state."""
    entry = {
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "level": level,
        "message": message
    }
    workflow_state["logs"].append(entry)
    print(f"[{entry['timestamp']}] {message}")


def load_output_file(filename: str) -> dict:
    """Load a JSON file from the output directory."""
    path = OUTPUT_DIR / filename
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return {}


def save_output_file(filename: str, data: dict):
    """Save data to the output directory."""
    path = OUTPUT_DIR / filename
    with open(path, 'w') as f:
        json.dump(data, f, indent=2)


# ============================================================
# ROUTES
# ============================================================

@app.route('/')
def index():
    """Main dashboard page."""
    # Load available job descriptions
    jd_files = []
    if JD_DIR.exists():
        for jd_file in sorted(JD_DIR.glob("*.json")):
            with open(jd_file) as f:
                jd = json.load(f)
            jd_files.append({
                "filename": jd_file.name,
                "job_id": jd.get("job_id", ""),
                "job_title": jd.get("job_title", jd_file.stem),
                "department": jd.get("department", ""),
                "location": jd.get("company", {}).get("location", "")
            })
    
    # Count available resumes
    resume_count = 0
    if RESUMES_DIR.exists():
        resume_count = len(list(RESUMES_DIR.glob("*.pdf")) + list(RESUMES_DIR.glob("*.docx")))
    
    return render_template(
        'dashboard.html',
        job_descriptions=jd_files,
        resume_count=resume_count,
        workflow_state=workflow_state
    )


@app.route('/api/status')
def get_status():
    """Get current workflow status."""
    return jsonify(workflow_state)


@app.route('/api/start', methods=['POST'])
def start_workflow():
    """Start the HR screening pipeline."""
    global workflow_state, orchestrator
    
    data = request.json or {}
    jd_filename = data.get("job_description", "ai_engineer.json")
    top_n = int(data.get("top_n", 5))
    min_score = int(data.get("min_score", 60))
    
    jd_path = JD_DIR / jd_filename
    if not jd_path.exists():
        return jsonify({"error": f"Job description not found: {jd_filename}"}), 400
    
    # Reset state
    workflow_state.update({
        "status": "running",
        "current_step": 0,
        "logs": [],
        "error": None,
        "parsed_resumes": [],
        "scored_candidates": [],
        "shortlist": {},
        "emails": {},
        "bias_report": {}
    })
    
    # Run pipeline in background thread
    def run_pipeline():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(
                _run_pipeline_async(str(jd_path), top_n, min_score)
            )
        except Exception as e:
            workflow_state["status"] = "error"
            workflow_state["error"] = str(e)
            log(f"Pipeline error: {e}", "error")
        finally:
            loop.close()
    
    thread = Thread(target=run_pipeline, daemon=True)
    thread.start()
    
    return jsonify({"status": "started", "message": "Pipeline started"})


async def _run_pipeline_async(jd_path: str, top_n: int, min_score: int):
    """Run the pipeline asynchronously."""
    global orchestrator, workflow_state
    
    # Load JD
    with open(jd_path) as f:
        jd_data = json.load(f)
    
    workflow_state["job_title"] = jd_data.get("job_title", "Unknown")
    workflow_state["job_id"] = jd_data.get("job_id", "JD-001")
    
    log(f"Starting pipeline for: {workflow_state['job_title']}")
    
    # Initialize orchestrator
    if not orchestrator:
        log("Initializing CUGA agents with WatsonX AI...")
        orchestrator = HRScreeningOrchestrator()
        await orchestrator.setup_all_policies()
        log("All agents initialized with bias prevention policies")
    
    # Run pipeline (non-interactive - dashboard handles HITL)
    result = await orchestrator.run_full_pipeline(
        job_description_file=jd_path,
        top_n=top_n,
        min_score=min_score,
        interactive=False  # Dashboard handles HITL
    )
    
    workflow_state["status"] = "awaiting_approval"
    workflow_state["current_step"] = 4
    
    # Load results
    shortlist = load_output_file("shortlist_pending.json")
    if shortlist:
        workflow_state["shortlist"] = shortlist
        log(f"Shortlist ready: {shortlist.get('shortlisted_count', 0)} candidates")
    
    bias_report = load_output_file("bias_report.json")
    if bias_report:
        workflow_state["bias_report"] = bias_report
    
    log("Pipeline paused - awaiting human approval of shortlist")


@app.route('/api/shortlist')
def get_shortlist():
    """Get the current candidate shortlist."""
    shortlist = load_output_file("shortlist_pending.json")
    if not shortlist:
        shortlist = workflow_state.get("shortlist", {})
    return jsonify(shortlist)


@app.route('/api/candidate/<candidate_id>/approve', methods=['POST'])
def approve_candidate(candidate_id: str):
    """Approve an individual candidate."""
    shortlist = load_output_file("shortlist_pending.json")
    if not shortlist:
        return jsonify({"error": "No shortlist found"}), 400
    
    # Find and update candidate status
    found = False
    for candidate in shortlist.get("shortlisted_candidates", []):
        if candidate.get("candidate_id") == candidate_id:
            candidate["individual_status"] = "approved"
            found = True
            break
    
    if not found:
        return jsonify({"error": f"Candidate {candidate_id} not found"}), 404
    
    save_output_file("shortlist_pending.json", shortlist)
    log(f"Candidate {candidate_id} approved")
    
    return jsonify({
        "status": "approved",
        "candidate_id": candidate_id
    })


@app.route('/api/candidate/<candidate_id>/reject', methods=['POST'])
def reject_candidate(candidate_id: str):
    """Reject an individual candidate."""
    data = request.json or {}
    reason = data.get("reason", "Not specified")
    
    shortlist = load_output_file("shortlist_pending.json")
    if not shortlist:
        return jsonify({"error": "No shortlist found"}), 400
    
    # Find and update candidate status
    found = False
    for candidate in shortlist.get("shortlisted_candidates", []):
        if candidate.get("candidate_id") == candidate_id:
            candidate["individual_status"] = "rejected"
            candidate["rejection_reason"] = reason
            found = True
            break
    
    if not found:
        return jsonify({"error": f"Candidate {candidate_id} not found"}), 404
    
    save_output_file("shortlist_pending.json", shortlist)
    log(f"Candidate {candidate_id} rejected - Reason: {reason}")
    
    return jsonify({
        "status": "rejected",
        "candidate_id": candidate_id,
        "reason": reason
    })


@app.route('/api/candidate/<candidate_id>/undo', methods=['POST'])
def undo_candidate_decision(candidate_id: str):
    """Undo approval/rejection decision for a candidate."""
    shortlist = load_output_file("shortlist_pending.json")
    if not shortlist:
        return jsonify({"error": "No shortlist found"}), 400
    
    # Find and reset candidate status
    found = False
    for candidate in shortlist.get("shortlisted_candidates", []):
        if candidate.get("candidate_id") == candidate_id:
            candidate["individual_status"] = "pending"
            if "rejection_reason" in candidate:
                del candidate["rejection_reason"]
            found = True
            break
    
    if not found:
        return jsonify({"error": f"Candidate {candidate_id} not found"}), 404
    
    save_output_file("shortlist_pending.json", shortlist)
    log(f"Decision undone for candidate {candidate_id}")
    
    return jsonify({
        "status": "pending",
        "candidate_id": candidate_id
    })


@app.route('/api/approve_shortlist', methods=['POST'])
def approve_shortlist():
    """Approve the candidate shortlist and trigger email generation."""
    global workflow_state
    
    data = request.json or {}
    approved_by = data.get("approved_by", "HR Manager")
    
    # Load current shortlist
    shortlist = load_output_file("shortlist_pending.json")
    if not shortlist:
        return jsonify({"error": "No shortlist found to approve"}), 400
    
    # Filter only approved candidates
    all_candidates = shortlist.get("shortlisted_candidates", [])
    approved_candidates = [c for c in all_candidates if c.get("individual_status") == "approved"]
    
    if not approved_candidates:
        return jsonify({"error": "No candidates have been individually approved. Please approve at least one candidate."}), 400
    
    # Update shortlist with only approved candidates
    shortlist["shortlisted_candidates"] = approved_candidates
    shortlist["approved_candidates"] = approved_candidates
    shortlist["shortlisted_count"] = len(approved_candidates)
    
    # Finalize shortlist
    finalized_result = finalize_shortlist.invoke({
        "shortlist_json": json.dumps(shortlist),
        "approved_by": approved_by
    })
    finalized_data = json.loads(finalized_result)
    finalized_data["job_title"] = workflow_state.get("job_title", "Unknown Position")
    finalized_data["approved_candidates"] = approved_candidates
    
    save_output_file("shortlist_approved.json", finalized_data)
    
    workflow_state["shortlist"] = finalized_data
    workflow_state["current_step"] = 5
    workflow_state["status"] = "generating_emails"
    
    log(f"Shortlist approved by {approved_by} - {len(approved_candidates)} candidates")
    
    # Generate emails in background
    def generate_emails():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(_generate_emails_async(finalized_data))
        except Exception as e:
            log(f"Email generation error: {e}", "error")
        finally:
            loop.close()
    
    thread = Thread(target=generate_emails, daemon=True)
    thread.start()
    
    return jsonify({
        "status": "approved",
        "approved_by": approved_by,
        "approved_count": len(approved_candidates),
        "message": "Shortlist approved. Generating email drafts..."
    })


async def _generate_emails_async(finalized_data: dict):
    """Generate email drafts asynchronously."""
    global workflow_state
    
    # Load all scored candidates for rejection emails
    scored = workflow_state.get("scored_candidates", [])
    if not scored:
        scored_file = load_output_file("scored_candidates.json")
        scored = scored_file.get("ranked_candidates", [])
    
    emails_result = generate_batch_emails.invoke({
        "approved_shortlist_json": json.dumps(finalized_data),
        "all_candidates_json": json.dumps({"ranked_candidates": scored})
    })
    emails_data = json.loads(emails_result)
    
    save_email_drafts.invoke({"emails_json": json.dumps(emails_data)})
    
    workflow_state["emails"] = emails_data
    workflow_state["current_step"] = 6
    workflow_state["status"] = "completed"
    
    log(f"Generated {emails_data.get('invitation_emails_count', 0)} invitation emails")
    log(f"Generated {emails_data.get('rejection_emails_count', 0)} rejection emails")
    log("Pipeline complete! Review email drafts in the dashboard.")


@app.route('/api/reject_shortlist', methods=['POST'])
def reject_shortlist():
    """Reject the shortlist and reset the pipeline."""
    global workflow_state
    
    data = request.json or {}
    reason = data.get("reason", "Not specified")
    rejected_by = data.get("rejected_by", "HR Manager")
    
    workflow_state["status"] = "rejected"
    workflow_state["current_step"] = 0
    
    log(f"Shortlist rejected by {rejected_by}. Reason: {reason}", "warning")
    
    return jsonify({
        "status": "rejected",
        "rejected_by": rejected_by,
        "reason": reason,
        "message": "Shortlist rejected. You can restart the pipeline with different criteria."
    })


@app.route('/api/emails')
def get_emails():
    """Get all generated email drafts."""
    emails = load_output_file("email_drafts.json")
    if not emails:
        emails = workflow_state.get("emails", {})
    return jsonify(emails)


@app.route('/api/emails/<email_id>/approve', methods=['POST'])
def approve_email(email_id: str):
    """Approve a specific email draft."""
    emails = load_output_file("email_drafts.json")
    
    all_emails = (
        emails.get("invitation_emails", []) +
        emails.get("rejection_emails", [])
    )
    
    for email in all_emails:
        if email.get("email_id") == email_id:
            email["status"] = "APPROVED"
            email["approved_at"] = datetime.now().isoformat()
            break
    
    save_output_file("email_drafts.json", emails)
    log(f"Email {email_id} approved")
    
    return jsonify({"status": "approved", "email_id": email_id})


@app.route('/api/emails/<email_id>/edit', methods=['POST'])
def edit_email(email_id: str):
    """Edit an email draft."""
    data = request.json or {}
    emails = load_output_file("email_drafts.json")
    
    all_emails = (
        emails.get("invitation_emails", []) +
        emails.get("rejection_emails", [])
    )
    
    for email in all_emails:
        if email.get("email_id") == email_id:
            if "subject" in data:
                email["subject"] = data["subject"]
            if "body" in data:
                email["body"] = data["body"]
            email["status"] = "EDITED"
            email["edited_at"] = datetime.now().isoformat()
            break
    
    save_output_file("email_drafts.json", emails)
    log(f"Email {email_id} edited")
    
    return jsonify({"status": "edited", "email_id": email_id})


@app.route('/api/bias_report')
def get_bias_report():
    """Get the bias prevention report."""
    report = load_output_file("bias_report.json")
    if not report:
        report = workflow_state.get("bias_report", {})
    return jsonify(report)


@app.route('/api/reset', methods=['POST'])
def reset_workflow():
    """Reset the workflow state."""
    global workflow_state
    workflow_state.update({
        "status": "idle",
        "current_step": 0,
        "logs": [],
        "error": None,
        "parsed_resumes": [],
        "scored_candidates": [],
        "shortlist": {},
        "emails": {},
        "bias_report": {}
    })
    log("Workflow reset")
    return jsonify({"status": "reset"})


@app.route('/api/job_descriptions')
def get_job_descriptions():
    """Get list of available job descriptions."""
    jd_files = []
    if JD_DIR.exists():
        for jd_file in sorted(JD_DIR.glob("*.json")):
            with open(jd_file) as f:
                jd = json.load(f)
            jd_files.append({
                "filename": jd_file.name,
                "job_id": jd.get("job_id", ""),
                "job_title": jd.get("job_title", jd_file.stem),
                "department": jd.get("department", ""),
                "experience_required": jd.get("company", {}).get("experience_required", "")
            })
    return jsonify(jd_files)


@app.route('/api/send_emails', methods=['POST'])
def send_approved_emails():
    """Send all approved emails to candidates."""
    global workflow_state
    
    # Load email drafts
    emails = load_output_file("email_drafts.json")
    if not emails:
        return jsonify({"error": "No email drafts found"}), 400
    
    # Send emails in background
    def send_emails():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(_send_emails_async(emails))
        except Exception as e:
            log(f"Email sending error: {e}", "error")
        finally:
            loop.close()
    
    thread = Thread(target=send_emails, daemon=True)
    thread.start()
    
    workflow_state["status"] = "sending_emails"
    log("Sending approved emails to candidates...")
    
    return jsonify({
        "status": "sending",
        "message": "Sending approved emails in background"
    })


async def _send_emails_async(emails_data: dict):
    """Send emails asynchronously."""
    global workflow_state
    
    result = send_batch_approved_emails.invoke({
        "approved_emails_json": json.dumps(emails_data)
    })
    
    result_data = json.loads(result)
    
    if result_data.get("success"):
        sent_count = result_data.get("successfully_sent", 0)
        failed_count = result_data.get("failed", 0)
        
        workflow_state["status"] = "emails_sent"
        workflow_state["current_step"] = 7
        
        log(f"✅ Sent {sent_count} emails successfully")
        if failed_count > 0:
            log(f"⚠️ {failed_count} emails failed to send", "warning")
    else:
        workflow_state["status"] = "email_send_failed"
        log(f"❌ Email sending failed: {result_data.get('error', 'Unknown error')}", "error")


@app.route('/api/sent_emails')
def get_sent_emails():
    """Get summary of all sent emails."""
    result = get_sent_emails_summary.invoke({})
    return jsonify(json.loads(result))


@app.route('/api/sent_emails/resend/<email_id>', methods=['POST'])
def resend_email(email_id: str):
    """Resend a failed email."""
    from agents.email_sender_agent import resend_failed_email
    
    result = resend_failed_email.invoke({"email_id": email_id})
    result_data = json.loads(result)
    
    if result_data.get("success"):
        log(f"Email {email_id} resent successfully")
        return jsonify({"status": "resent", "email_id": email_id})
    else:
        log(f"Failed to resend email {email_id}: {result_data.get('error')}", "error")
        return jsonify({"error": result_data.get("error")}), 400


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    port = int(os.getenv("DASHBOARD_PORT", "5001"))
    
    print("\n" + "="*60)
    print("🌐 HR Screening Agent - HITL Dashboard")
    print("="*60)
    print(f"   URL: http://localhost:{port}")
    print(f"   Job Descriptions: {JD_DIR}")
    print(f"   Resumes: {RESUMES_DIR}")
    print(f"   Output: {OUTPUT_DIR}")
    print("="*60)
    print("\n💡 Steps:")
    print("   1. Select a job description")
    print("   2. Click 'Start Screening'")
    print("   3. Review AI-generated shortlist")
    print("   4. Approve or modify the shortlist")
    print("   5. Review and approve email drafts")
    print("="*60 + "\n")
    
    app.run(host="0.0.0.0", port=port, debug=False)
