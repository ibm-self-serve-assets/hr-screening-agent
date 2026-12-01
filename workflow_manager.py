"""
Workflow Manager for HR Screening Agent
Supports multiple workflow types: Fixed, Intent-based, and Chat-based
"""
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any
from enum import Enum


class WorkflowType(Enum):
    """Types of workflows supported"""
    FIXED = "fixed"  # Predefined step-by-step workflow (original behavior)
    INTENT = "intent"  # Intent-based workflow (user specifies goal)
    CHAT = "chat"  # Conversational workflow (interactive)


class WorkflowStatus(Enum):
    """Workflow execution status"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    REJECTED = "rejected"
    FAILED = "failed"


class WorkflowManager:
    """
    Manages different types of workflows for HR screening
    """
    
    def __init__(self, storage_dir: str = "output"):
        self.storage_dir = Path(storage_dir).resolve()
        self.storage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.workflow_file = self.storage_dir / "workflow_state.json"
        self.chat_history_file = self.storage_dir / "chat_history.json"
        
    def create_fixed_workflow(self, job_description_file: str, 
                             resumes_directory: str = "data/resumes",
                             top_n: int = 5,
                             min_score: int = 60) -> Dict:
        """
        Create a predefined fixed workflow with specific steps (original behavior)
        """
        workflow = {
            "id": f"FIXED-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "type": WorkflowType.FIXED.value,
            "created_at": datetime.now().isoformat(),
            "job_description_file": job_description_file,
            "resumes_directory": resumes_directory,
            "top_n": top_n,
            "min_score": min_score,
            "current_step": 0,
            "status": WorkflowStatus.PENDING.value,
            "completed": False,
            "steps": [
                {
                    "id": 1,
                    "name": "Parse Resumes",
                    "status": WorkflowStatus.PENDING.value,
                    "requires_approval": False,
                    "description": "Extract text from all PDF/DOCX resumes using Docling",
                    "agent": "ResumeParserAgent",
                    "data": None
                },
                {
                    "id": 2,
                    "name": "Anonymize Candidates",
                    "status": WorkflowStatus.PENDING.value,
                    "requires_approval": False,
                    "description": "Remove PII (emails, phones, social URLs) to prevent bias",
                    "agent": "BiasGuardAgent",
                    "data": None
                },
                {
                    "id": 3,
                    "name": "Score Candidates",
                    "status": WorkflowStatus.PENDING.value,
                    "requires_approval": False,
                    "description": "Match resumes against job description using WatsonX AI",
                    "agent": "JobMatcherAgent",
                    "data": None
                },
                {
                    "id": 4,
                    "name": "Validate for Bias",
                    "status": WorkflowStatus.PENDING.value,
                    "requires_approval": False,
                    "description": "Check scores for bias and generate compliance report",
                    "agent": "BiasGuardAgent",
                    "data": None
                },
                {
                    "id": 5,
                    "name": "Create Shortlist",
                    "status": WorkflowStatus.PENDING.value,
                    "requires_approval": True,
                    "approval_message": "Review and approve the AI-generated shortlist",
                    "description": f"Select top {top_n} candidates scoring above {min_score}",
                    "agent": "ShortlistAgent",
                    "data": None
                },
                {
                    "id": 6,
                    "name": "Generate Emails",
                    "status": WorkflowStatus.PENDING.value,
                    "requires_approval": False,
                    "description": "Draft personalized interview invitations and rejection emails",
                    "agent": "EmailDraftAgent",
                    "data": None
                }
            ]
        }
        
        self._save_workflow(workflow)
        return workflow
    
    def create_intent_workflow(self, user_intent: str, context: Optional[Dict] = None) -> Dict:
        """
        Create an intent-based workflow based on user's goal
        
        Examples:
        - "Find candidates with Python and ML experience"
        - "Shortlist senior developers with 5+ years experience"
        - "Get top 3 candidates for data scientist role"
        - "Who has experience with AWS and Kubernetes?"
        """
        workflow = {
            "id": f"INTENT-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "type": WorkflowType.INTENT.value,
            "created_at": datetime.now().isoformat(),
            "user_intent": user_intent,
            "context": context or {},
            "status": WorkflowStatus.IN_PROGRESS.value,
            "completed": False,
            "parsed_intent": self._parse_intent(user_intent),
            "execution_plan": [],
            "results": {
                "candidates": [],
                "shortlist": [],
                "reasoning": "",
                "metadata": {}
            }
        }
        
        # Generate execution plan based on intent
        workflow["execution_plan"] = self._generate_execution_plan(
            workflow["parsed_intent"]
        )
        
        self._save_workflow(workflow)
        return workflow
    
    def create_chat_workflow(self, session_id: Optional[str] = None) -> Dict:
        """
        Create a conversational chat-based workflow
        """
        session_id = session_id or f"CHAT-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        workflow = {
            "id": session_id,
            "type": WorkflowType.CHAT.value,
            "created_at": datetime.now().isoformat(),
            "status": WorkflowStatus.IN_PROGRESS.value,
            "completed": False,
            "conversation_history": [],
            "context": {
                "parsed_resumes": [],
                "job_description": None,
                "scored_candidates": [],
                "current_shortlist": [],
                "filters_applied": [],
                "last_action": None
            },
            "user_preferences": {
                "min_score": 70,
                "max_candidates": 10,
                "required_skills": [],
                "preferred_experience": None,
                "auto_approve": False
            },
            "statistics": {
                "total_messages": 0,
                "actions_performed": 0,
                "candidates_reviewed": 0
            }
        }
        
        self._save_workflow(workflow)
        return workflow
    
    def _parse_intent(self, user_intent: str) -> Dict:
        """
        Parse user intent to extract key information
        """
        intent_lower = user_intent.lower()
        
        parsed = {
            "action": None,
            "filters": {},
            "requirements": [],
            "output_format": "shortlist",
            "confidence": 0.0
        }
        
        # Detect primary action
        action_keywords = {
            "search": ["find", "search", "look for", "show me", "list"],
            "shortlist": ["shortlist", "select", "choose", "pick"],
            "rank": ["rank", "order", "sort", "prioritize"],
            "compare": ["compare", "evaluate", "assess"],
            "score": ["score", "rate", "evaluate"],
            "filter": ["filter", "narrow", "refine", "with", "having"]
        }
        
        for action, keywords in action_keywords.items():
            if any(kw in intent_lower for kw in keywords):
                parsed["action"] = action
                parsed["confidence"] = 0.8
                break
        
        # Extract skills
        common_skills = [
            "python", "java", "javascript", "typescript", "react", "angular", "vue",
            "ml", "machine learning", "ai", "artificial intelligence",
            "data science", "nlp", "natural language processing",
            "computer vision", "deep learning", "neural networks",
            "aws", "azure", "gcp", "cloud", "docker", "kubernetes", "devops",
            "sql", "nosql", "mongodb", "postgresql", "mysql", "redis",
            "pytorch", "tensorflow", "scikit-learn", "pandas", "numpy",
            "rest api", "graphql", "microservices", "agile", "scrum"
        ]
        found_skills = [skill for skill in common_skills if skill in intent_lower]
        if found_skills:
            parsed["requirements"].extend(found_skills)
            parsed["filters"]["skills"] = found_skills
        
        # Extract experience level
        if "senior" in intent_lower:
            parsed["filters"]["experience_level"] = "senior"
        elif "junior" in intent_lower:
            parsed["filters"]["experience_level"] = "junior"
        elif "mid" in intent_lower or "intermediate" in intent_lower:
            parsed["filters"]["experience_level"] = "mid"
        elif "lead" in intent_lower or "principal" in intent_lower:
            parsed["filters"]["experience_level"] = "lead"
        
        # Extract years of experience
        import re
        years_patterns = [
            r'(\d+)\+?\s*years?',
            r'(\d+)\+?\s*yrs?',
            r'(\d+)\+?\s*year',
        ]
        for pattern in years_patterns:
            years_match = re.search(pattern, intent_lower)
            if years_match:
                parsed["filters"]["min_years"] = int(years_match.group(1))
                break
        
        # Extract number of candidates
        top_patterns = [
            r'top\s+(\d+)',
            r'best\s+(\d+)',
            r'(\d+)\s+candidates?',
            r'(\d+)\s+people'
        ]
        for pattern in top_patterns:
            top_match = re.search(pattern, intent_lower)
            if top_match:
                parsed["filters"]["limit"] = int(top_match.group(1))
                break
        
        # Extract job role
        roles = [
            "engineer", "developer", "scientist", "manager", "designer",
            "analyst", "architect", "consultant", "specialist", "lead"
        ]
        for role in roles:
            if role in intent_lower:
                parsed["filters"]["job_role"] = role
                break
        
        # Extract education requirements
        education_keywords = ["phd", "masters", "bachelor", "degree", "mba"]
        for edu in education_keywords:
            if edu in intent_lower:
                parsed["filters"]["education"] = edu
                break
        
        return parsed
    
    def _generate_execution_plan(self, parsed_intent: Dict) -> List[Dict]:
        """
        Generate execution plan based on parsed intent
        """
        plan = []
        action = parsed_intent.get("action")
        
        # Always start with parsing if we need candidate data
        if action in ["search", "shortlist", "rank", "score", "compare"]:
            plan.append({
                "step": "parse_resumes",
                "description": "Parse all resumes from directory",
                "required": True
            })
        
        # Add scoring if needed
        if action in ["shortlist", "rank", "score", "compare"]:
            plan.append({
                "step": "load_job_description",
                "description": "Load job description for matching",
                "required": True
            })
            plan.append({
                "step": "score_candidates",
                "description": "Score candidates against job requirements",
                "required": True
            })
        
        # Add filtering if filters are present
        if parsed_intent.get("filters"):
            plan.append({
                "step": "apply_filters",
                "description": f"Apply filters: {parsed_intent['filters']}",
                "required": True
            })
        
        # Add final action
        if action == "shortlist":
            plan.append({
                "step": "create_shortlist",
                "description": "Create final shortlist",
                "required": True
            })
        elif action == "rank":
            plan.append({
                "step": "rank_candidates",
                "description": "Rank candidates by score",
                "required": True
            })
        elif action in ["search", "filter"]:
            plan.append({
                "step": "display_results",
                "description": "Display matching candidates",
                "required": True
            })
        
        return plan
    
    def update_step_status(self, workflow_id: str, step_id: int, 
                          status: WorkflowStatus, data: Optional[Dict] = None) -> Dict:
        """
        Update the status of a specific step in fixed workflow
        """
        workflow = self.load_workflow(workflow_id)
        
        if workflow["type"] != WorkflowType.FIXED.value:
            raise ValueError("Can only update steps in fixed workflows")
        
        for step in workflow["steps"]:
            if step["id"] == step_id:
                step["status"] = status.value
                step["updated_at"] = datetime.now().isoformat()
                if data:
                    step["data"] = data
                break
        
        # Update current step
        if status == WorkflowStatus.COMPLETED:
            workflow["current_step"] = step_id
        
        self._save_workflow(workflow)
        return workflow
    
    def add_chat_message(self, workflow_id: str, role: str, message: str,
                        metadata: Optional[Dict] = None) -> Dict:
        """
        Add a message to chat workflow history
        """
        workflow = self.load_workflow(workflow_id)
        
        if workflow["type"] != WorkflowType.CHAT.value:
            raise ValueError("Can only add messages to chat workflows")
        
        chat_entry = {
            "timestamp": datetime.now().isoformat(),
            "role": role,  # "user" or "assistant"
            "message": message,
            "metadata": metadata or {}
        }
        
        workflow["conversation_history"].append(chat_entry)
        workflow["statistics"]["total_messages"] += 1
        
        self._save_workflow(workflow)
        
        return chat_entry
    
    def update_chat_context(self, workflow_id: str, context_updates: Dict) -> Dict:
        """
        Update context in chat workflow
        """
        workflow = self.load_workflow(workflow_id)
        
        if workflow["type"] != WorkflowType.CHAT.value:
            raise ValueError("Can only update context for chat workflows")
        
        workflow["context"].update(context_updates)
        workflow["context"]["last_updated"] = datetime.now().isoformat()
        
        self._save_workflow(workflow)
        
        return workflow["context"]
    
    def update_intent_results(self, workflow_id: str, results: Dict) -> Dict:
        """
        Update results in intent workflow
        """
        workflow = self.load_workflow(workflow_id)
        
        if workflow["type"] != WorkflowType.INTENT.value:
            raise ValueError("Can only update results for intent workflows")
        
        workflow["results"].update(results)
        workflow["results"]["updated_at"] = datetime.now().isoformat()
        
        self._save_workflow(workflow)
        
        return workflow["results"]
    
    def complete_workflow(self, workflow_id: str, final_status: WorkflowStatus = WorkflowStatus.COMPLETED) -> Dict:
        """
        Mark workflow as completed
        """
        workflow = self.load_workflow(workflow_id)
        workflow["completed"] = True
        workflow["status"] = final_status.value
        workflow["completed_at"] = datetime.now().isoformat()
        
        self._save_workflow(workflow)
        
        return workflow
    
    def load_workflow(self, workflow_id: Optional[str] = None) -> Dict:
        """Load workflow state"""
        if not self.workflow_file.exists():
            return {}
        
        with open(self.workflow_file, 'r') as f:
            workflows = json.load(f)
        
        if workflow_id:
            return workflows.get(workflow_id, {})
        
        # Return most recent workflow
        if workflows:
            sorted_workflows = sorted(
                workflows.values(),
                key=lambda x: x.get("created_at", ""),
                reverse=True
            )
            return sorted_workflows[0] if sorted_workflows else {}
        return {}
    
    def _save_workflow(self, workflow: Dict):
        """Save workflow state"""
        workflows = {}
        if self.workflow_file.exists():
            with open(self.workflow_file, 'r') as f:
                try:
                    workflows = json.load(f)
                except:
                    workflows = {}
        
        workflows[workflow["id"]] = workflow
        
        with open(self.workflow_file, 'w') as f:
            json.dump(workflows, f, indent=2)
    
    def get_all_workflows(self) -> List[Dict]:
        """Get all workflows"""
        if not self.workflow_file.exists():
            return []
        
        with open(self.workflow_file, 'r') as f:
            workflows = json.load(f)
        
        return sorted(
            workflows.values(),
            key=lambda x: x.get("created_at", ""),
            reverse=True
        )
    
    def get_workflows_by_type(self, workflow_type: WorkflowType) -> List[Dict]:
        """Get workflows of specific type"""
        all_workflows = self.get_all_workflows()
        return [w for w in all_workflows if w.get("type") == workflow_type.value]
    
    def get_workflow_summary(self, workflow_id: str) -> str:
        """Get a human-readable summary of workflow"""
        workflow = self.load_workflow(workflow_id)
        
        if not workflow:
            return "Workflow not found"
        
        wf_type = workflow.get("type", "unknown")
        status = workflow.get("status", "unknown")
        created = workflow.get("created_at", "unknown")
        
        summary = f"Workflow: {workflow_id}\n"
        summary += f"Type: {wf_type.upper()}\n"
        summary += f"Status: {status.upper()}\n"
        summary += f"Created: {created}\n"
        
        if wf_type == WorkflowType.FIXED.value:
            current_step = workflow.get("current_step", 0)
            total_steps = len(workflow.get("steps", []))
            summary += f"Progress: {current_step}/{total_steps} steps completed\n"
            
        elif wf_type == WorkflowType.INTENT.value:
            intent = workflow.get("user_intent", "")
            summary += f"Intent: {intent}\n"
            plan_steps = len(workflow.get("execution_plan", []))
            summary += f"Execution Plan: {plan_steps} steps\n"
            
        elif wf_type == WorkflowType.CHAT.value:
            msg_count = workflow.get("statistics", {}).get("total_messages", 0)
            summary += f"Messages: {msg_count}\n"
            actions = workflow.get("statistics", {}).get("actions_performed", 0)
            summary += f"Actions Performed: {actions}\n"
        
        return summary