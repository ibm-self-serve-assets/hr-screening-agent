"""
Agent 4: Shortlist Agent
Creates the final candidate shortlist with CUGA Human-in-the-Loop (HITL) approval gate.
Uses CUGA ToolApproval policy to pause execution and require human confirmation.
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

# ============================================================
# SHORTLIST TOOLS
# ============================================================

@tool
def create_shortlist(
    ranked_candidates_json: str,
    top_n: int = 5,
    min_score: int = 60
) -> str:
    """
    Create a candidate shortlist from ranked candidates.
    Filters by minimum score and selects top N candidates.
    
    Args:
        ranked_candidates_json: JSON string with ranked candidates from rank_candidates tool
        top_n: Maximum number of candidates to shortlist (default: 5)
        min_score: Minimum score threshold to include (default: 60)
        
    Returns:
        JSON string with shortlisted candidates ready for human review
    """
    try:
        data = json.loads(ranked_candidates_json) if isinstance(ranked_candidates_json, str) else ranked_candidates_json
        
        candidates = data.get("ranked_candidates", data.get("validated_candidates", []))
        if isinstance(data, list):
            candidates = data
        
        if not candidates:
            return json.dumps({
                "success": False,
                "error": "No candidates found to shortlist"
            })
        
        # Filter by minimum score
        qualified = [
            c for c in candidates
            if c.get("overall_score", 0) >= min_score
        ]
        
        # Sort by score descending
        qualified.sort(key=lambda x: x.get("overall_score", 0), reverse=True)
        
        # Take top N
        shortlisted = qualified[:top_n]
        
        # Add shortlist metadata
        for i, candidate in enumerate(shortlisted):
            candidate["shortlist_rank"] = i + 1
            candidate["shortlisted"] = True
            candidate["shortlist_status"] = "PENDING_HUMAN_APPROVAL"
        
        # Candidates that didn't make the shortlist
        not_shortlisted = [
            c for c in candidates
            if c.get("candidate_id") not in [s.get("candidate_id") for s in shortlisted]
        ]
        
        shortlist_data = {
            "success": True,
            "shortlist_id": f"SL-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            "created_at": datetime.now().isoformat(),
            "total_candidates_evaluated": len(candidates),
            "qualified_candidates": len(qualified),
            "shortlisted_count": len(shortlisted),
            "not_shortlisted_count": len(not_shortlisted),
            "min_score_threshold": min_score,
            "top_n_requested": top_n,
            "shortlisted_candidates": shortlisted,
            "not_shortlisted_candidates": not_shortlisted,
            "status": "PENDING_HUMAN_APPROVAL",
            "next_step": "Human review and approval required via HITL dashboard"
        }
        
        # Save to output file
        output_file = OUTPUT_DIR / "shortlist_pending.json"
        with open(output_file, 'w') as f:
            json.dump(shortlist_data, f, indent=2)
        
        return json.dumps(shortlist_data, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def finalize_shortlist(shortlist_json: str, approved_by: str = "HR Manager") -> str:
    """
    Finalize the candidate shortlist after human approval.
    
    ⚠️ REQUIRES HUMAN APPROVAL - This tool is protected by CUGA ToolApproval policy.
    Execution will pause until a human reviews and approves the shortlist.
    
    Args:
        shortlist_json: JSON string with the approved shortlist
        approved_by: Name/role of the human who approved the shortlist
        
    Returns:
        JSON string with finalized shortlist ready for email generation
    """
    try:
        data = json.loads(shortlist_json) if isinstance(shortlist_json, str) else shortlist_json
        
        shortlisted = data.get("shortlisted_candidates", [])
        
        if not shortlisted:
            return json.dumps({
                "success": False,
                "error": "No shortlisted candidates found"
            })
        
        # Mark as approved
        for candidate in shortlisted:
            candidate["shortlist_status"] = "APPROVED"
            candidate["approved_by"] = approved_by
            candidate["approved_at"] = datetime.now().isoformat()
        
        finalized = {
            "success": True,
            "shortlist_id": data.get("shortlist_id", f"SL-{datetime.now().strftime('%Y%m%d-%H%M%S')}"),
            "finalized_at": datetime.now().isoformat(),
            "approved_by": approved_by,
            "total_approved": len(shortlisted),
            "approved_candidates": shortlisted,
            "status": "APPROVED",
            "next_step": "Generate interview invitation emails for approved candidates"
        }
        
        # Save finalized shortlist
        output_file = OUTPUT_DIR / "shortlist_approved.json"
        with open(output_file, 'w') as f:
            json.dump(finalized, f, indent=2)
        
        return json.dumps(finalized, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def get_shortlist_summary(shortlist_json: str) -> str:
    """
    Generate a human-readable summary of the candidate shortlist for review.
    
    Args:
        shortlist_json: JSON string with shortlist data
        
    Returns:
        JSON string with formatted summary for human review
    """
    try:
        data = json.loads(shortlist_json) if isinstance(shortlist_json, str) else shortlist_json
        
        shortlisted = data.get("shortlisted_candidates", [])
        
        summary_lines = [
            f"📋 CANDIDATE SHORTLIST SUMMARY",
            f"{'='*50}",
            f"Shortlist ID: {data.get('shortlist_id', 'N/A')}",
            f"Created: {data.get('created_at', 'N/A')}",
            f"Total Evaluated: {data.get('total_candidates_evaluated', 0)}",
            f"Shortlisted: {len(shortlisted)}",
            f"Min Score Threshold: {data.get('min_score_threshold', 60)}",
            f"{'='*50}",
            f"",
            f"TOP CANDIDATES:"
        ]
        
        for candidate in shortlisted:
            score = candidate.get("overall_score", 0)
            cid = candidate.get("candidate_id", "unknown")
            rank = candidate.get("shortlist_rank", "?")
            priority = candidate.get("priority_label", "")
            recommendation = candidate.get("recommendation", "")
            
            summary_lines.extend([
                f"",
                f"#{rank} | {cid}",
                f"   Score: {score}/100 | {priority}",
                f"   Recommendation: {recommendation}",
                f"   Bias Check: {'✅ Passed' if candidate.get('bias_check_passed', True) else '⚠️ Review Required'}",
            ])
            
            strengths = candidate.get("strengths", [])
            if strengths:
                summary_lines.append(f"   Key Strengths: {', '.join(strengths[:3])}")
        
        summary_lines.extend([
            f"",
            f"{'='*50}",
            f"STATUS: {data.get('status', 'PENDING')}",
            f"ACTION REQUIRED: Human review and approval needed"
        ])
        
        return json.dumps({
            "success": True,
            "summary_text": "\n".join(summary_lines),
            "shortlist_data": data,
            "candidates_count": len(shortlisted)
        })
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def save_shortlist_to_file(shortlist_json: str, filename: str = "shortlist.json") -> str:
    """
    Save the candidate shortlist to the output directory.
    
    Args:
        shortlist_json: JSON string with shortlist data
        filename: Output filename (default: shortlist.json)
        
    Returns:
        JSON string with save confirmation and file path
    """
    try:
        data = json.loads(shortlist_json) if isinstance(shortlist_json, str) else shortlist_json
        
        output_file = OUTPUT_DIR / filename
        with open(output_file, 'w') as f:
            json.dump(data, f, indent=2)
        
        return json.dumps({
            "success": True,
            "saved_to": str(output_file.absolute()),
            "file_size_kb": round(output_file.stat().st_size / 1024, 1)
        })
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


# ============================================================
# SHORTLIST AGENT CLASS
# ============================================================

class ShortlistAgent:
    """
    Agent 4: Shortlist Agent with CUGA Human-in-the-Loop
    
    Responsibilities:
    - Create ranked candidate shortlist
    - Apply CUGA ToolApproval policy (HITL gate)
    - Pause execution for human review
    - Resume after human approval via ActionResponse
    - Save approved shortlist for email generation
    """
    
    def __init__(self):
        """Initialize the Shortlist Agent with CUGA HITL capabilities."""
        from cuga import CugaAgent
        
        self.tools = [
            create_shortlist,
            get_shortlist_summary,
            save_shortlist_to_file,
            finalize_shortlist
        ]
        
        self.agent = CugaAgent(tools=self.tools)
        self.policy_ids = {}
        self.thread_id = "shortlist-001"
        
        print("✅ Shortlist Agent initialized")
        print(f"   Tools: {len(self.tools)}")
        print(f"   HITL: Enabled (finalize_shortlist requires human approval)")
    
    async def setup_hitl_policy(self):
        """Set up the CUGA ToolApproval HITL policy for shortlist finalization."""
        try:
            from policies.bias_prevention import SHORTLIST_APPROVAL_MESSAGE
            
            policy_id = await self.agent.policies.add_tool_approval(
                name="Human Approval Gate for Shortlist Finalization",
                description=(
                    "Requires human review and approval before the candidate shortlist "
                    "is finalized. This is the critical HITL checkpoint ensuring HR "
                    "oversight of all hiring decisions."
                ),
                required_tools=["finalize_shortlist"],
                approval_message=SHORTLIST_APPROVAL_MESSAGE,
                priority=100
            )
            self.policy_ids['shortlist_approval'] = policy_id
            print(f"   HITL Policy: Active (ID: {policy_id})")
            return policy_id
            
        except Exception as e:
            print(f"   ⚠️ HITL Policy setup warning: {e}")
            return None
    
    async def create_and_present_shortlist(
        self,
        ranked_candidates: list,
        top_n: int = 5,
        min_score: int = 60,
        thread_id: str = "shortlist-001"
    ) -> dict:
        """
        Create shortlist and present for human review.
        Execution will pause at finalize_shortlist due to HITL policy.
        
        Args:
            ranked_candidates: List of ranked candidate dicts
            top_n: Number of candidates to shortlist
            min_score: Minimum score threshold
            thread_id: CUGA thread ID for HITL state management
            
        Returns:
            dict with shortlist result (may be paused for approval)
        """
        self.thread_id = thread_id
        candidates_json = json.dumps({"ranked_candidates": ranked_candidates})
        
        task = (
            f"1. Create a shortlist of top {top_n} candidates (min score: {min_score}) "
            f"   using create_shortlist\n"
            f"2. Generate a summary using get_shortlist_summary for human review\n"
            f"3. Save the shortlist using save_shortlist_to_file\n"
            f"4. Finalize the shortlist using finalize_shortlist (requires human approval)\n\n"
            f"Ranked candidates: {candidates_json[:2000]}...\n\n"
            f"Present the shortlist clearly showing each candidate's score, rank, "
            f"recommendation, and bias check status."
        )
        
        print(f"\n📋 Shortlist Agent: Creating shortlist (top {top_n}, min score: {min_score})")
        result = await self.agent.invoke(task, thread_id=thread_id)
        
        # Check if execution was paused for HITL approval
        answer_lower = result.answer.lower()
        is_paused = any(phrase in answer_lower for phrase in [
            "paused for approval", "awaiting approval", "human review required",
            "approval needed", "waiting for confirmation"
        ])
        
        return {
            "agent": "ShortlistAgent",
            "answer": result.answer,
            "thread_id": thread_id,
            "status": "paused_for_approval" if is_paused else "success",
            "requires_human_approval": is_paused
        }
    
    async def resume_after_approval(
        self,
        approved: bool,
        approved_by: str = "HR Manager",
        thread_id: str = None
    ) -> dict:
        """
        Resume shortlist finalization after human approval/rejection.
        
        Args:
            approved: True to approve, False to reject
            approved_by: Name of the approver
            thread_id: Thread ID to resume (uses stored thread_id if None)
            
        Returns:
            dict with finalization result
        """
        from datetime import datetime
        
        try:
            from cuga.backend.cuga_graph.nodes.human_in_the_loop.followup_model import (
                ActionResponse, ActionType
            )
            
            tid = thread_id or self.thread_id
            
            approval = ActionResponse(
                action_id="tool_approval",
                response_type=ActionType.CONFIRMATION,
                confirmed=approved,
                timestamp=datetime.now().isoformat(),
                user_id=approved_by,
                session_id=tid
            )
            
            result = await self.agent.invoke(
                None,  # No new message - just resuming
                thread_id=tid,
                action_response=approval
            )
            
            status = "approved_and_finalized" if approved else "rejected"
            print(f"\n{'✅' if approved else '❌'} Shortlist {status} by {approved_by}")
            
            return {
                "agent": "ShortlistAgent",
                "answer": result.answer,
                "thread_id": tid,
                "status": status,
                "approved": approved,
                "approved_by": approved_by
            }
            
        except Exception as e:
            # Fallback: directly finalize without CUGA HITL
            print(f"   HITL resume fallback: {e}")
            
            shortlist_file = OUTPUT_DIR / "shortlist_pending.json"
            if shortlist_file.exists():
                with open(shortlist_file) as f:
                    shortlist_data = json.load(f)
                
                if approved:
                    result_json = finalize_shortlist.invoke({
                        "shortlist_json": json.dumps(shortlist_data),
                        "approved_by": approved_by
                    })
                    return {
                        "agent": "ShortlistAgent",
                        "answer": result_json,
                        "status": "approved_and_finalized",
                        "approved": True
                    }
                else:
                    return {
                        "agent": "ShortlistAgent",
                        "answer": "Shortlist rejected by human reviewer",
                        "status": "rejected",
                        "approved": False
                    }
            
            return {
                "agent": "ShortlistAgent",
                "answer": str(e),
                "status": "error"
            }


if __name__ == "__main__":
    import asyncio
    
    async def test():
        agent = ShortlistAgent()
        await agent.setup_hitl_policy()
        print("Shortlist Agent ready with HITL policy")
    
    asyncio.run(test())
