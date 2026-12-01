"""
Policy Tracker Module
Tracks and displays how CUGA policies are applied throughout the HR screening workflow.
Provides detailed visibility into policy enforcement at each phase.
"""

import json
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path
from enum import Enum


class PolicyType(Enum):
    """Types of CUGA policies"""
    INTENT_GUARD = "Intent Guard"
    PLAYBOOK = "Playbook"
    TOOL_GUIDE = "Tool Guide"
    TOOL_APPROVAL = "Tool Approval"
    OUTPUT_FORMATTER = "Output Formatter"


class PolicyEvent:
    """Represents a policy application event"""
    
    def __init__(
        self,
        policy_type: PolicyType,
        policy_name: str,
        phase: str,
        action: str,
        status: str,
        details: Optional[Dict] = None
    ):
        self.timestamp = datetime.now().isoformat()
        self.policy_type = policy_type.value
        self.policy_name = policy_name
        self.phase = phase
        self.action = action
        self.status = status
        self.details = details or {}
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            "timestamp": self.timestamp,
            "policy_type": self.policy_type,
            "policy_name": self.policy_name,
            "phase": self.phase,
            "action": self.action,
            "status": self.status,
            "details": self.details
        }


class PolicyTracker:
    """
    Tracks policy application throughout the workflow.
    Provides detailed visibility into how policies are enforced.
    """
    
    def __init__(self, output_dir: str = "output"):
        self.output_dir = Path(output_dir).resolve()
        self.output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.events: List[PolicyEvent] = []
        self.policy_stats = {
            "total_checks": 0,
            "policies_applied": 0,
            "policies_triggered": 0,
            "bias_flags": 0,
            "human_reviews_required": 0
        }
        self.phase_details = {}
    
    def log_policy_setup(self, agent_name: str, policies: Dict[str, Any]):
        """Log policy setup for an agent"""
        for policy_name, policy_id in policies.items():
            if policy_id:
                event = PolicyEvent(
                    policy_type=self._get_policy_type(policy_name),
                    policy_name=policy_name,
                    phase="Setup",
                    action="Policy Registered",
                    status="Active",
                    details={
                        "agent": agent_name,
                        "policy_id": str(policy_id)
                    }
                )
                self.events.append(event)
                self.policy_stats["policies_applied"] += 1
    
    def log_intent_guard_check(
        self,
        phase: str,
        input_text: str,
        blocked: bool,
        reason: Optional[str] = None
    ):
        """Log Intent Guard policy check"""
        event = PolicyEvent(
            policy_type=PolicyType.INTENT_GUARD,
            policy_name="Bias Prevention Guard",
            phase=phase,
            action="Intent Check",
            status="BLOCKED" if blocked else "PASSED",
            details={
                "input_preview": input_text[:200],
                "blocked": blocked,
                "reason": reason or "No bias detected"
            }
        )
        self.events.append(event)
        self.policy_stats["total_checks"] += 1
        if blocked:
            self.policy_stats["policies_triggered"] += 1
    
    def log_playbook_application(
        self,
        phase: str,
        playbook_name: str,
        steps_followed: List[str]
    ):
        """Log Playbook policy application"""
        event = PolicyEvent(
            policy_type=PolicyType.PLAYBOOK,
            policy_name=playbook_name,
            phase=phase,
            action="Workflow Guidance Applied",
            status="APPLIED",
            details={
                "steps_count": len(steps_followed),
                "steps": steps_followed
            }
        )
        self.events.append(event)
        self.policy_stats["policies_applied"] += 1
    
    def log_tool_guide_injection(
        self,
        phase: str,
        tool_name: str,
        guidelines_applied: str
    ):
        """Log Tool Guide policy injection"""
        event = PolicyEvent(
            policy_type=PolicyType.TOOL_GUIDE,
            policy_name=f"Guidelines for {tool_name}",
            phase=phase,
            action="Guidelines Injected",
            status="INJECTED",
            details={
                "tool": tool_name,
                "guidelines_preview": guidelines_applied[:300]
            }
        )
        self.events.append(event)
        self.policy_stats["policies_applied"] += 1
    
    def log_tool_approval_gate(
        self,
        phase: str,
        tool_name: str,
        approved: bool,
        approved_by: Optional[str] = None
    ):
        """Log Tool Approval (HITL) gate"""
        event = PolicyEvent(
            policy_type=PolicyType.TOOL_APPROVAL,
            policy_name="Human Approval Gate",
            phase=phase,
            action="Human Review Required",
            status="APPROVED" if approved else "REJECTED",
            details={
                "tool": tool_name,
                "approved": approved,
                "approved_by": approved_by or "Unknown",
                "human_in_loop": True
            }
        )
        self.events.append(event)
        self.policy_stats["human_reviews_required"] += 1
        if approved:
            self.policy_stats["policies_applied"] += 1
    
    def log_output_formatter(
        self,
        phase: str,
        format_applied: str,
        validation_passed: bool
    ):
        """Log Output Formatter policy"""
        event = PolicyEvent(
            policy_type=PolicyType.OUTPUT_FORMATTER,
            policy_name="Structured Output Format",
            phase=phase,
            action="Format Validation",
            status="VALID" if validation_passed else "INVALID",
            details={
                "format": format_applied,
                "validation_passed": validation_passed
            }
        )
        self.events.append(event)
        self.policy_stats["total_checks"] += 1
    
    def log_bias_check(
        self,
        phase: str,
        candidate_id: str,
        passed: bool,
        flags: Optional[List[str]] = None
    ):
        """Log bias check result"""
        event = PolicyEvent(
            policy_type=PolicyType.INTENT_GUARD,
            policy_name="Bias Detection Check",
            phase=phase,
            action="Bias Validation",
            status="PASSED" if passed else "FLAGGED",
            details={
                "candidate_id": candidate_id,
                "passed": passed,
                "flags": flags or [],
                "requires_review": not passed
            }
        )
        self.events.append(event)
        self.policy_stats["total_checks"] += 1
        if not passed:
            self.policy_stats["bias_flags"] += 1
    
    def log_phase_completion(
        self,
        phase: str,
        policies_applied: List[str],
        results: Dict[str, Any]
    ):
        """Log completion of a workflow phase with policy summary"""
        self.phase_details[phase] = {
            "timestamp": datetime.now().isoformat(),
            "policies_applied": policies_applied,
            "results": results,
            "status": "COMPLETED"
        }
    
    def get_phase_summary(self, phase: str) -> str:
        """Get a formatted summary of policies applied in a phase"""
        events_in_phase = [e for e in self.events if e.phase == phase]
        
        if not events_in_phase:
            return f"No policy events recorded for phase: {phase}"
        
        summary = f"\n{'='*70}\n"
        summary += f"📋 POLICY APPLICATION SUMMARY - {phase}\n"
        summary += f"{'='*70}\n"
        
        # Group by policy type
        by_type = {}
        for event in events_in_phase:
            policy_type = event.policy_type
            if policy_type not in by_type:
                by_type[policy_type] = []
            by_type[policy_type].append(event)
        
        for policy_type, events in by_type.items():
            summary += f"\n🛡️  {policy_type}:\n"
            for event in events:
                status_icon = "✅" if event.status in ["PASSED", "APPLIED", "APPROVED", "VALID"] else "⚠️"
                summary += f"   {status_icon} {event.action}: {event.status}\n"
                if event.details:
                    for key, value in event.details.items():
                        if key not in ["input_preview", "guidelines_preview"]:
                            summary += f"      • {key}: {value}\n"
        
        summary += f"{'='*70}\n"
        return summary
    
    def get_full_report(self) -> str:
        """Generate a comprehensive policy application report"""
        report = f"\n{'='*70}\n"
        report += f"🛡️  CUGA POLICY APPLICATION REPORT\n"
        report += f"{'='*70}\n"
        report += f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        
        # Overall statistics
        report += f"📊 Overall Statistics:\n"
        report += f"   • Total Policy Checks: {self.policy_stats['total_checks']}\n"
        report += f"   • Policies Applied: {self.policy_stats['policies_applied']}\n"
        report += f"   • Policies Triggered: {self.policy_stats['policies_triggered']}\n"
        report += f"   • Bias Flags Raised: {self.policy_stats['bias_flags']}\n"
        report += f"   • Human Reviews Required: {self.policy_stats['human_reviews_required']}\n\n"
        
        # Policy breakdown by type
        report += f"📋 Policy Breakdown by Type:\n"
        policy_counts = {}
        for event in self.events:
            policy_type = event.policy_type
            policy_counts[policy_type] = policy_counts.get(policy_type, 0) + 1
        
        for policy_type, count in sorted(policy_counts.items()):
            report += f"   • {policy_type}: {count} applications\n"
        
        # Phase-by-phase breakdown
        report += f"\n{'─'*70}\n"
        report += f"📍 Phase-by-Phase Policy Application:\n"
        report += f"{'─'*70}\n"
        
        phases = list(dict.fromkeys([e.phase for e in self.events]))
        for phase in phases:
            phase_events = [e for e in self.events if e.phase == phase]
            report += f"\n🔹 {phase} ({len(phase_events)} policy events)\n"
            
            for event in phase_events:
                status_icon = self._get_status_icon(event.status)
                report += f"   {status_icon} [{event.policy_type}] {event.action}: {event.status}\n"
        
        report += f"\n{'='*70}\n"
        return report
    
    def save_report(self, filename: str = "policy_application_report.json"):
        """Save detailed policy report to JSON file"""
        report_data = {
            "generated_at": datetime.now().isoformat(),
            "statistics": self.policy_stats,
            "events": [e.to_dict() for e in self.events],
            "phase_details": self.phase_details
        }
        
        report_file = self.output_dir / filename
        with open(report_file, 'w') as f:
            json.dump(report_data, f, indent=2)
        
        return report_file
    
    def _get_policy_type(self, policy_name: str) -> PolicyType:
        """Determine policy type from policy name"""
        name_lower = policy_name.lower()
        if "intent" in name_lower or "guard" in name_lower:
            return PolicyType.INTENT_GUARD
        elif "playbook" in name_lower:
            return PolicyType.PLAYBOOK
        elif "guide" in name_lower:
            return PolicyType.TOOL_GUIDE
        elif "approval" in name_lower:
            return PolicyType.TOOL_APPROVAL
        elif "formatter" in name_lower or "output" in name_lower:
            return PolicyType.OUTPUT_FORMATTER
        return PolicyType.INTENT_GUARD
    
    def _get_status_icon(self, status: str) -> str:
        """Get emoji icon for status"""
        status_upper = status.upper()
        if status_upper in ["PASSED", "APPLIED", "APPROVED", "VALID", "ACTIVE"]:
            return "✅"
        elif status_upper in ["BLOCKED", "FLAGGED", "REJECTED", "INVALID"]:
            return "⚠️"
        elif status_upper in ["INJECTED"]:
            return "💉"
        else:
            return "ℹ️"


# Global tracker instance
_global_tracker: Optional[PolicyTracker] = None


def get_tracker() -> PolicyTracker:
    """Get or create the global policy tracker"""
    global _global_tracker
    if _global_tracker is None:
        _global_tracker = PolicyTracker()
    return _global_tracker


def reset_tracker():
    """Reset the global tracker"""
    global _global_tracker
    _global_tracker = PolicyTracker()


# Made with Bob