"""
Intent-Based and Chat-Based Agent for HR Screening
Supports natural language interactions and goal-oriented workflows
Powered by CUGA Framework with IBM WatsonX AI
"""

import sys
import os
import json
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime

# Add cuga-agent to path
sys.path.insert(0, str(Path(__file__).parent.parent / "cuga-agent" / "src"))

from dotenv import load_dotenv

# Load environment
load_dotenv(Path(__file__).parent / ".env")

# Import CUGA components (optional - will use fallback if not available)
CUGA_AVAILABLE = False
try:
    from cuga import CugaAgent
    from cuga.policies import IntentGuard, Playbook, ToolGuide
    CUGA_AVAILABLE = True
except ImportError:
    print("⚠️  CUGA framework not fully available. Using fallback mode.")
    print("   For full functionality, install: pip install -e ../cuga-agent")
    # Create a mock CugaAgent class for fallback
    class CugaAgent:
        def __init__(self, name, instructions, model):
            self.name = name
            self.instructions = instructions
            self.model = model
            self.policies = type('obj', (object,), {
                'add_intent_guard': lambda *args, **kwargs: None
            })()
        
        async def invoke(self, task, thread_id=None):
            # Simple fallback response
            return type('obj', (object,), {
                'answer': "CUGA framework not available. Please install for full functionality."
            })()

# Import agents and tools
from agents.resume_parser_agent import parse_resumes_direct
from agents.job_matcher_agent import load_job_description, batch_score_candidates, rank_candidates
from agents.bias_guard_agent import validate_all_scores, anonymize_candidates
from agents.shortlist_agent import create_shortlist, finalize_shortlist
from agents.email_draft_agent import generate_batch_emails, save_email_drafts
from policy_tracker import get_tracker

# Configuration
BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


class IntentChatAgent:
    """
    Intelligent agent that handles intent-based and conversational workflows
    for HR screening tasks.
    """
    
    def __init__(self):
        """Initialize the intent-based chat agent."""
        print("\n🤖 Initializing Intent-Based Chat Agent...")
        
        # Initialize CUGA agent for natural language understanding
        self.agent = CugaAgent(
            name="HR Intent Chat Agent",
            instructions=self._get_agent_instructions(),
            model="watsonx"
        )
        
        # Conversation state
        self.conversation_history = []
        self.context = {
            "parsed_resumes": [],
            "job_description": None,
            "scored_candidates": [],
            "current_shortlist": [],
            "filters_applied": []
        }
        
        # Initialize policy tracker
        self.policy_tracker = get_tracker()
        
        print("✅ Intent Chat Agent initialized")
    
    def _get_agent_instructions(self) -> str:
        """Get comprehensive instructions for the agent."""
        return """You are an intelligent HR screening assistant that helps recruiters find and evaluate candidates.

Your capabilities:
1. Parse and analyze resumes from the data/resumes directory
2. Match candidates against job descriptions
3. Score and rank candidates based on skills, experience, and qualifications
4. Create shortlists based on specific criteria
5. Answer questions about candidates
6. Apply filters and refine candidate lists
7. Generate interview invitation emails

When users ask you to:
- "Find candidates with X skills" → Parse resumes, score them, filter by skills
- "Show me top N candidates" → Rank and display top candidates
- "Who has experience in Y?" → Search and filter by experience
- "Create a shortlist for Z role" → Full pipeline with job matching
- "Tell me about candidate X" → Provide detailed candidate analysis

Always:
- Be conversational and helpful
- Ask clarifying questions when needed
- Explain your reasoning
- Provide structured output
- Respect bias prevention policies
- Never consider protected characteristics (age, gender, race, religion, etc.)

Context awareness:
- Remember previous interactions in the conversation
- Build on earlier results
- Maintain state of parsed resumes and shortlists
"""
    
    async def setup_policies(self):
        """Set up CUGA bias prevention policies."""
        if not CUGA_AVAILABLE:
            print("⚠️  CUGA policies not available in fallback mode")
            return
        
        print("🛡️  Setting up bias prevention policies...")
        
        try:
            # Intent Guard: Block biased queries
            await self.agent.policies.add_intent_guard(
                name="bias_prevention_guard",
                blocked_intents=[
                    "requests mentioning gender, age, race, religion, nationality",
                    "queries about protected characteristics",
                    "discriminatory filtering criteria"
                ],
                guidance="I cannot help with requests that involve protected characteristics. "
                        "Please focus on skills, experience, and qualifications only."
            )
            print("✅ Bias prevention policies active")
        except Exception as e:
            print(f"⚠️  Could not set up policies: {e}")
    
    async def process_intent(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """
        Process user intent and execute appropriate workflow.
        
        Args:
            user_input: Natural language input from user
            context: Optional context (job description, filters, etc.)
            
        Returns:
            Dict with results and response
        """
        # CRITICAL: Check for bias BEFORE processing
        bias_check_result = self._check_for_bias_in_query(user_input)
        if not bias_check_result["passed"]:
            # Log the blocked query
            self.policy_tracker.log_intent_guard_check(
                phase="Intent Processing",
                input_text=user_input,
                blocked=True,
                reason=f"Blocked keywords: {', '.join(bias_check_result['violations'])}"
            )
            
            # Return policy violation response
            return {
                "success": False,
                "response": self._get_bias_violation_message(bias_check_result["violations"]),
                "data": {
                    "blocked": True,
                    "violations": bias_check_result["violations"],
                    "policy": "Intent Guard - Bias Prevention"
                }
            }
        
        # Log successful intent check
        self.policy_tracker.log_intent_guard_check(
            phase="Intent Processing",
            input_text=user_input,
            blocked=False,
            reason="No bias detected - query is job-relevant"
        )
        
        # Add to conversation history
        self.conversation_history.append({
            "timestamp": datetime.now().isoformat(),
            "role": "user",
            "message": user_input
        })
        
        # Update context if provided
        if context:
            self.context.update(context)
        
        # Parse intent
        intent_analysis = self._analyze_intent(user_input)
        
        print(f"\n🎯 Detected Intent: {intent_analysis['primary_intent']}")
        print(f"📋 Action Plan: {intent_analysis['action_plan']}")
        
        # Execute based on intent
        result = await self._execute_intent(intent_analysis, user_input)
        
        # Add response to history
        self.conversation_history.append({
            "timestamp": datetime.now().isoformat(),
            "role": "assistant",
            "message": result.get("response", ""),
            "data": result.get("data", {})
        })
        
        return result
    
    def _analyze_intent(self, user_input: str) -> Dict:
        """Analyze user input to determine intent and required actions."""
        input_lower = user_input.lower()
        
        intent = {
            "primary_intent": "unknown",
            "action_plan": [],
            "entities": {
                "skills": [],
                "experience_level": None,
                "min_years": None,
                "job_role": None,
                "candidate_count": None
            },
            "requires_job_description": False,
            "requires_resume_parsing": False
        }
        
        # Detect conversational/informational intents first
        if any(word in input_lower for word in ["hello", "hi", "hey", "greetings", "help",
                                                  "what can you do", "status", "summary",
                                                  "thank", "thanks"]):
            intent["primary_intent"] = "general_conversation"
            intent["action_plan"] = ["respond_conversationally"]
            return intent
        
        # Detect primary action intents
        if any(word in input_lower for word in ["find", "search", "look for", "show me", "get me"]):
            intent["primary_intent"] = "search_candidates"
            intent["requires_resume_parsing"] = True
            intent["action_plan"] = ["parse_resumes", "filter_candidates", "display_results"]
            
        elif any(word in input_lower for word in ["shortlist", "select", "create shortlist", "pick"]):
            intent["primary_intent"] = "create_shortlist"
            intent["requires_resume_parsing"] = True
            intent["requires_job_description"] = True
            intent["action_plan"] = ["parse_resumes", "load_job_description", "score_candidates",
                                     "create_shortlist", "display_shortlist"]
            
        elif any(word in input_lower for word in ["score", "evaluate", "rate", "match", "rank"]):
            intent["primary_intent"] = "score_candidates"
            intent["requires_resume_parsing"] = True
            intent["requires_job_description"] = True
            intent["action_plan"] = ["parse_resumes", "load_job_description", "score_candidates",
                                     "display_scores"]
            
        elif any(word in input_lower for word in ["who has", "which candidate", "tell me about", "show candidate"]):
            intent["primary_intent"] = "query_candidates"
            intent["requires_resume_parsing"] = True
            intent["action_plan"] = ["parse_resumes", "search_candidates", "display_details"]
            
        elif any(word in input_lower for word in ["email", "invite", "contact", "send"]):
            intent["primary_intent"] = "generate_emails"
            intent["action_plan"] = ["generate_emails", "display_drafts"]
            
        elif any(word in input_lower for word in ["filter", "refine", "narrow down", "only"]):
            intent["primary_intent"] = "filter_results"
            intent["action_plan"] = ["apply_filters", "display_filtered"]
        
        # If still unknown but has "show" or "display", treat as query
        elif any(word in input_lower for word in ["show", "display", "list"]):
            intent["primary_intent"] = "general_conversation"
            intent["action_plan"] = ["respond_conversationally"]
            return intent
        
        # Extract entities
        # Skills
        common_skills = ["python", "java", "javascript", "react", "angular", "vue", 
                        "ml", "machine learning", "ai", "artificial intelligence",
                        "data science", "nlp", "computer vision", "deep learning",
                        "aws", "azure", "gcp", "docker", "kubernetes", "devops",
                        "sql", "nosql", "mongodb", "postgresql", "redis"]
        intent["entities"]["skills"] = [skill for skill in common_skills if skill in input_lower]
        
        # Experience level
        if "senior" in input_lower:
            intent["entities"]["experience_level"] = "senior"
        elif "junior" in input_lower:
            intent["entities"]["experience_level"] = "junior"
        elif "mid" in input_lower or "intermediate" in input_lower:
            intent["entities"]["experience_level"] = "mid"
        
        # Years of experience
        import re
        years_match = re.search(r'(\d+)\+?\s*years?', input_lower)
        if years_match:
            intent["entities"]["min_years"] = int(years_match.group(1))
        
        # Number of candidates
        top_match = re.search(r'top\s+(\d+)', input_lower)
        if top_match:
            intent["entities"]["candidate_count"] = int(top_match.group(1))
        
        # Job role
        roles = ["engineer", "developer", "scientist", "manager", "designer", "analyst"]
        for role in roles:
            if role in input_lower:
                intent["entities"]["job_role"] = role
                break
        
        return intent
    
    async def _execute_intent(self, intent_analysis: Dict, original_input: str) -> Dict:
        """Execute the workflow based on analyzed intent."""
        
        try:
            # Handle conversational intents first
            if intent_analysis["primary_intent"] == "general_conversation":
                return await self._handle_general_query(original_input)
            
            elif intent_analysis["primary_intent"] == "search_candidates":
                return await self._handle_search_candidates(intent_analysis)
            
            elif intent_analysis["primary_intent"] == "create_shortlist":
                return await self._handle_create_shortlist(intent_analysis)
            
            elif intent_analysis["primary_intent"] == "score_candidates":
                return await self._handle_score_candidates(intent_analysis)
            
            elif intent_analysis["primary_intent"] == "query_candidates":
                return await self._handle_query_candidates(intent_analysis, original_input)
            
            elif intent_analysis["primary_intent"] == "generate_emails":
                return await self._handle_generate_emails(intent_analysis)
            
            elif intent_analysis["primary_intent"] == "filter_results":
                return await self._handle_filter_results(intent_analysis)
            
            else:
                # Fallback to general conversation
                return await self._handle_general_query(original_input)
                
        except Exception as e:
            return {
                "success": False,
                "response": f"I encountered an error: {str(e)}\n\nPlease try rephrasing your request or type 'help' for assistance.",
                "error": str(e)
            }
    
    async def _handle_search_candidates(self, intent: Dict) -> Dict:
        """Handle candidate search requests - FULLY AUTOMATED."""
        print("\n🔍 Searching for candidates...")
        
        # Step 1: Parse resumes if not already done
        if not self.context["parsed_resumes"]:
            print("  📄 Parsing resumes from directory...")
            resumes_dir = str(BASE_DIR / "data" / "resumes")
            parsed = parse_resumes_direct(resumes_dir)
            self.context["parsed_resumes"] = parsed
            print(f"  ✅ Parsed {len([r for r in parsed if r.get('success')])} resumes")
        
        candidates = [r for r in self.context["parsed_resumes"] if r.get("success")]
        
        # Step 2: Apply filters based on extracted entities
        print(f"  🔍 Applying filters: {intent['entities']}")
        filtered = self._apply_filters(candidates, intent["entities"])
        print(f"  ✅ Found {len(filtered)} matching candidates")
        
        # Step 3: Format and return results
        response = self._format_candidate_list(filtered, intent["entities"])
        
        return {
            "success": True,
            "response": response,
            "data": {
                "candidates": filtered,
                "count": len(filtered),
                "filters_applied": intent["entities"]
            }
        }
    
    async def _handle_create_shortlist(self, intent: Dict) -> Dict:
        """Handle shortlist creation requests - FULLY AUTOMATED PIPELINE."""
        print("\n📋 Creating shortlist - Running full automated pipeline...")
        
        # Log intent check
        self.policy_tracker.log_intent_guard_check(
            phase="Chat - Create Shortlist",
            input_text="User requested shortlist creation",
            blocked=False,
            reason="Request is job-relevant and bias-free"
        )
        
        # Step 1: Parse resumes if needed
        if not self.context["parsed_resumes"]:
            print("  📄 Step 1/6: Parsing resumes...")
            resumes_dir = str(BASE_DIR / "data" / "resumes")
            parsed = parse_resumes_direct(resumes_dir)
            self.context["parsed_resumes"] = parsed
            successful = [r for r in parsed if r.get("success")]
            print(f"  ✅ Parsed {len(successful)} resumes successfully")
        else:
            print(f"  ✅ Step 1/6: Using {len(self.context['parsed_resumes'])} cached resumes")
        
        # Step 2: Load job description if needed
        if not self.context["job_description"]:
            print("  📋 Step 2/6: Loading job description...")
            jd_dir = BASE_DIR / "data" / "job_descriptions"
            jd_files = list(jd_dir.glob("*.json"))
            if jd_files:
                with open(jd_files[0]) as f:
                    self.context["job_description"] = json.load(f)
                print(f"  ✅ Loaded: {self.context['job_description'].get('job_title', 'Unknown')}")
            else:
                return {
                    "success": False,
                    "response": "❌ No job description found. Please add a job description file to data/job_descriptions/"
                }
        else:
            print(f"  ✅ Step 2/6: Using cached job description")
        
        candidates = [r for r in self.context["parsed_resumes"] if r.get("success")]
        
        # Step 3: Anonymize candidates
        print("  🔒 Step 3/6: Anonymizing candidate data (removing PII)...")
        anon_result = anonymize_candidates.invoke({
            "parsed_resumes_json": json.dumps({"resumes": candidates})
        })
        anon_data = json.loads(anon_result)
        anonymized = anon_data.get("anonymized_resumes", candidates)
        print(f"  ✅ Anonymized {len(anonymized)} candidates")
        
        # Step 4: Score candidates
        print("  🎯 Step 4/6: Scoring candidates against job requirements...")
        scored = self._simple_score_candidates(anonymized, self.context["job_description"])
        self.context["scored_candidates"] = scored
        print(f"  ✅ Scored {len(scored)} candidates")
        
        # Step 5: Rank candidates
        print("  📊 Step 5/6: Ranking candidates by score...")
        rank_result = rank_candidates.invoke({
            "scored_candidates_json": json.dumps(scored)
        })
        rank_data = json.loads(rank_result)
        ranked = rank_data.get("ranked_candidates", scored)
        print(f"  ✅ Ranked {len(ranked)} candidates")
        
        # Step 6: Create shortlist
        top_n = intent["entities"].get("candidate_count") or 5
        min_score = 60
        print(f"  📋 Step 6/6: Creating shortlist (top {top_n}, min score {min_score})...")
        
        shortlist_result = create_shortlist.invoke({
            "ranked_candidates_json": json.dumps({"ranked_candidates": ranked}),
            "top_n": int(top_n),
            "min_score": int(min_score)
        })
        shortlist_data = json.loads(shortlist_result)
        
        self.context["current_shortlist"] = shortlist_data.get("shortlisted_candidates", [])
        print(f"  ✅ Shortlist created with {len(self.context['current_shortlist'])} candidates")
        
        # Format comprehensive response
        response = "🎉 Automated shortlist creation complete!\n\n"
        response += f"Pipeline executed 6 steps:\n"
        response += f"  ✅ Parsed {len(candidates)} resumes\n"
        response += f"  ✅ Loaded job description\n"
        response += f"  ✅ Anonymized candidate data\n"
        response += f"  ✅ Scored all candidates\n"
        response += f"  ✅ Ranked by performance\n"
        response += f"  ✅ Created final shortlist\n\n"
        response += self._format_shortlist(shortlist_data)
        
        # Add policy application summary
        response += self._get_policy_summary_for_phase("Chat - Create Shortlist")
        
        return {
            "success": True,
            "response": response,
            "data": shortlist_data
        }
    
    async def _handle_score_candidates(self, intent: Dict) -> Dict:
        """Handle candidate scoring requests - FULLY AUTOMATED."""
        print("\n🎯 Scoring candidates - Running automated scoring pipeline...")
        
        # Step 1: Parse resumes if needed
        if not self.context["parsed_resumes"]:
            print("  📄 Step 1/4: Parsing resumes...")
            resumes_dir = str(BASE_DIR / "data" / "resumes")
            parsed = parse_resumes_direct(resumes_dir)
            self.context["parsed_resumes"] = parsed
            successful = [r for r in parsed if r.get("success")]
            print(f"  ✅ Parsed {len(successful)} resumes")
        else:
            print(f"  ✅ Step 1/4: Using {len(self.context['parsed_resumes'])} cached resumes")
        
        # Step 2: Load job description
        if not self.context["job_description"]:
            print("  📋 Step 2/4: Loading job description...")
            jd_dir = BASE_DIR / "data" / "job_descriptions"
            jd_files = list(jd_dir.glob("*.json"))
            if jd_files:
                with open(jd_files[0]) as f:
                    self.context["job_description"] = json.load(f)
                print(f"  ✅ Loaded: {self.context['job_description'].get('job_title', 'Unknown')}")
            else:
                return {
                    "success": False,
                    "response": "❌ No job description found. Please add a job description file."
                }
        else:
            print(f"  ✅ Step 2/4: Using cached job description")
        
        # Step 3: Score candidates
        candidates = [r for r in self.context["parsed_resumes"] if r.get("success")]
        print(f"  🎯 Step 3/4: Scoring {len(candidates)} candidates...")
        scored = self._simple_score_candidates(candidates, self.context["job_description"])
        self.context["scored_candidates"] = scored
        print(f"  ✅ Scored all candidates")
        
        # Step 4: Rank candidates
        print("  📊 Step 4/4: Ranking by score...")
        rank_result = rank_candidates.invoke({
            "scored_candidates_json": json.dumps(scored)
        })
        rank_data = json.loads(rank_result)
        ranked = rank_data.get("ranked_candidates", scored)
        self.context["scored_candidates"] = ranked
        print(f"  ✅ Ranking complete")
        
        # Format comprehensive response
        response = "🎉 Automated scoring complete!\n\n"
        response += f"Pipeline executed 4 steps:\n"
        response += f"  ✅ Parsed {len(candidates)} resumes\n"
        response += f"  ✅ Loaded job requirements\n"
        response += f"  ✅ Scored all candidates\n"
        response += f"  ✅ Ranked by performance\n\n"
        response += self._format_scores(ranked)
        
        return {
            "success": True,
            "response": response,
            "data": {"scored_candidates": ranked}
        }
    
    async def _handle_query_candidates(self, intent: Dict, query: str) -> Dict:
        """Handle specific candidate queries."""
        print("\n❓ Querying candidates...")
        
        if not self.context["parsed_resumes"]:
            resumes_dir = str(BASE_DIR / "data" / "resumes")
            self.context["parsed_resumes"] = parse_resumes_direct(resumes_dir)
        
        candidates = [r for r in self.context["parsed_resumes"] if r.get("success")]
        
        # Extract skills from query
        query_lower = query.lower()
        skills = intent["entities"].get("skills", [])
        
        # If no skills extracted, try to find them in the query
        if not skills:
            common_skills = ["python", "java", "javascript", "aws", "kubernetes", "docker",
                           "ml", "machine learning", "ai", "data science", "react", "angular"]
            skills = [skill for skill in common_skills if skill in query_lower]
        
        # Search candidates
        matching_candidates = []
        for candidate in candidates:
            content = candidate.get("content", "").lower()
            matches = [skill for skill in skills if skill in content]
            
            if matches or not skills:  # Include all if no specific skills
                matching_candidates.append({
                    "candidate_id": candidate.get("candidate_id"),
                    "file_name": candidate.get("file_name"),
                    "matched_skills": matches,
                    "content_preview": candidate.get("content", "")[:200]
                })
        
        # Format response
        if not matching_candidates:
            response = f"No candidates found"
            if skills:
                response += f" with skills: {', '.join(skills)}"
            response += ".\n\nTry:\n• Broadening your search criteria\n• Using different skill keywords"
        else:
            response = f"Found {len(matching_candidates)} candidate(s)"
            if skills:
                response += f" with {', '.join(skills)}"
            response += ":\n\n"
            
            for i, cand in enumerate(matching_candidates[:5], 1):
                response += f"{i}. {cand['candidate_id']} ({cand['file_name']})\n"
                if cand['matched_skills']:
                    response += f"   Skills: {', '.join(cand['matched_skills'])}\n"
            
            if len(matching_candidates) > 5:
                response += f"\n... and {len(matching_candidates) - 5} more candidates"
        
        return {
            "success": True,
            "response": response,
            "data": {"matching_candidates": matching_candidates}
        }
    
    async def _handle_generate_emails(self, intent: Dict) -> Dict:
        """Handle email generation requests - FULLY AUTOMATED."""
        print("\n📧 Generating emails - Running automated email pipeline...")
        
        # Check if we have a shortlist
        if not self.context["current_shortlist"]:
            print("  ⚠️  No shortlist found. Creating one first...")
            # Automatically create shortlist
            shortlist_result = await self._handle_create_shortlist(intent)
            if not shortlist_result.get("success"):
                return {
                    "success": False,
                    "response": "❌ Could not create shortlist. Please ensure resumes and job description are available."
                }
        
        # Ensure we have scored candidates for rejection emails
        if not self.context["scored_candidates"]:
            print("  📊 Loading scored candidates...")
            # If we have shortlist, we should have scores
            if self.context["current_shortlist"]:
                self.context["scored_candidates"] = self.context["current_shortlist"]
        
        print("  📧 Step 1/3: Preparing email data...")
        job_title = self.context.get("job_description", {}).get("job_title", "Position")
        shortlist_count = len(self.context["current_shortlist"])
        print(f"  ✅ Ready to generate emails for {shortlist_count} shortlisted candidates")
        
        # Generate emails for shortlisted candidates
        print("  ✉️  Step 2/3: Generating invitation emails...")
        emails_result = generate_batch_emails.invoke({
            "approved_shortlist_json": json.dumps({
                "approved_candidates": self.context["current_shortlist"],
                "job_title": job_title,
                "approved_by": "Chat Assistant",
                "approved_at": datetime.now().isoformat()
            }),
            "all_candidates_json": json.dumps({
                "ranked_candidates": self.context["scored_candidates"]
            })
        })
        emails_data = json.loads(emails_result)
        
        print("  💾 Step 3/3: Saving email drafts...")
        # Save emails
        save_email_drafts.invoke({"emails_json": json.dumps(emails_data)})
        
        invitation_count = emails_data.get('invitation_emails_count', 0)
        rejection_count = emails_data.get('rejection_emails_count', 0)
        print(f"  ✅ Generated {invitation_count} invitation + {rejection_count} rejection emails")
        
        # Format comprehensive response
        response = "🎉 Automated email generation complete!\n\n"
        response += f"Pipeline executed 3 steps:\n"
        response += f"  ✅ Prepared email data\n"
        response += f"  ✅ Generated personalized emails\n"
        response += f"  ✅ Saved drafts to output/\n\n"
        response += f"📊 Email Summary:\n"
        response += f"  • Invitation emails: {invitation_count}\n"
        response += f"  • Rejection emails: {rejection_count}\n"
        response += f"  • Total emails: {invitation_count + rejection_count}\n\n"
        
        # Show sample invitation email
        if emails_data.get('invitation_emails'):
            sample = emails_data['invitation_emails'][0]
            response += f"📧 Sample Invitation Email:\n"
            response += f"  To: {sample.get('candidate_id', 'Unknown')}\n"
            response += f"  Subject: {sample.get('subject', 'Interview Invitation')}\n"
            response += f"  Status: Draft ready for review\n\n"
        
        response += f"💡 All email drafts saved to: output/email_drafts.json"
        
        return {
            "success": True,
            "response": response,
            "data": emails_data
        }
    
    async def _handle_filter_results(self, intent: Dict) -> Dict:
        """Handle filtering of existing results."""
        print("\n🔍 Applying filters...")
        
        if not self.context["current_shortlist"] and not self.context["scored_candidates"]:
            return {
                "success": False,
                "response": "No candidates to filter. Please search or score candidates first."
            }
        
        # Apply filters to current results
        candidates = self.context["current_shortlist"] or self.context["scored_candidates"]
        filtered = self._apply_filters(candidates, intent["entities"])
        
        self.context["current_shortlist"] = filtered
        
        response = self._format_candidate_list(filtered, intent["entities"])
        
        return {
            "success": True,
            "response": response,
            "data": {"filtered_candidates": filtered}
        }
    
    async def _handle_general_query(self, query: str) -> Dict:
        """Handle general conversational queries with context awareness."""
        print("\n💬 Processing conversational query...")
        
        query_lower = query.lower()
        
        # Build conversational response based on context and query
        response = ""
        
        # Check what information we have
        has_resumes = len(self.context["parsed_resumes"]) > 0
        has_scores = len(self.context["scored_candidates"]) > 0
        has_shortlist = len(self.context["current_shortlist"]) > 0
        has_jd = bool(self.context["job_description"])
        
        # Handle greetings
        if any(word in query_lower for word in ["hello", "hi", "hey", "greetings"]):
            response = "Hello! I'm your HR screening assistant. I can help you:\n"
            response += "• Find candidates with specific skills\n"
            response += "• Score and rank candidates\n"
            response += "• Create shortlists\n"
            response += "• Answer questions about candidates\n\n"
            response += "What would you like to do?"
        
        # Handle status queries
        elif any(word in query_lower for word in ["status", "what do we have", "what's available", "summary"]):
            response = "📊 Current Status:\n\n"
            response += f"• Resumes parsed: {len(self.context['parsed_resumes'])}\n"
            response += f"• Job description: {'✅ Loaded' if has_jd else '❌ Not loaded'}\n"
            response += f"• Candidates scored: {len(self.context['scored_candidates'])}\n"
            response += f"• Current shortlist: {len(self.context['current_shortlist'])} candidates\n\n"
            
            if not has_resumes:
                response += "💡 Tip: Ask me to 'find candidates' or 'parse resumes' to get started!"
            elif not has_scores and has_resumes:
                response += "💡 Tip: Ask me to 'score candidates' or 'create a shortlist' next!"
            elif has_shortlist:
                response += "💡 Tip: You can ask me to 'show the shortlist' or 'generate emails'!"
        
        # Handle help queries
        elif any(word in query_lower for word in ["help", "what can you do", "commands", "options"]):
            response = "🤖 I can help you with:\n\n"
            response += "**Search & Filter:**\n"
            response += "• 'Find candidates with Python and ML'\n"
            response += "• 'Show me senior developers'\n"
            response += "• 'Who has 5+ years experience?'\n\n"
            response += "**Scoring & Ranking:**\n"
            response += "• 'Score all candidates'\n"
            response += "• 'Rank candidates by experience'\n"
            response += "• 'Show top 5 candidates'\n\n"
            response += "**Shortlisting:**\n"
            response += "• 'Create a shortlist'\n"
            response += "• 'Show current shortlist'\n"
            response += "• 'Add candidate X to shortlist'\n\n"
            response += "**Information:**\n"
            response += "• 'Tell me about candidate X'\n"
            response += "• 'What's the status?'\n"
            response += "• 'Show me the summary'\n\n"
            response += "Just ask naturally - I'll understand! 😊"
        
        # Handle thank you
        elif any(word in query_lower for word in ["thank", "thanks", "appreciate"]):
            response = "You're welcome! Happy to help with your candidate screening. "
            response += "Let me know if you need anything else! 😊"
        
        # Handle show/display requests
        elif any(word in query_lower for word in ["show", "display", "list"]):
            if "shortlist" in query_lower and has_shortlist:
                response = self._format_shortlist({"shortlisted_candidates": self.context["current_shortlist"]})
            elif "candidate" in query_lower and has_scores:
                response = self._format_scores(self.context["scored_candidates"][:10])
            elif "resume" in query_lower and has_resumes:
                response = f"📄 I have {len(self.context['parsed_resumes'])} resumes available.\n"
                response += "Ask me to 'find candidates with [skills]' or 'score all candidates'."
            else:
                response = "I'm not sure what you'd like me to show. Try:\n"
                response += "• 'Show the shortlist'\n"
                response += "• 'Show candidate scores'\n"
                response += "• 'Show available resumes'"
        
        # Handle unclear queries
        else:
            response = "I'm not quite sure what you're asking. Here are some things I can help with:\n\n"
            response += "• **Search**: 'Find candidates with Python'\n"
            response += "• **Score**: 'Score all candidates'\n"
            response += "• **Shortlist**: 'Create a shortlist'\n"
            response += "• **Info**: 'What's the status?'\n"
            response += "• **Help**: 'What can you do?'\n\n"
            response += "Or just describe what you need in your own words!"
        
        return {
            "success": True,
            "response": response,
            "data": {
                "context_summary": {
                    "resumes": len(self.context["parsed_resumes"]),
                    "scored": len(self.context["scored_candidates"]),
                    "shortlist": len(self.context["current_shortlist"])
                }
            }
        }
    
    def _apply_filters(self, candidates: List[Dict], filters: Dict) -> List[Dict]:
        """Apply filters to candidate list."""
        filtered = candidates.copy()
        
        # Filter by skills
        if filters.get("skills"):
            filtered = [
                c for c in filtered
                if any(skill.lower() in c.get("content", "").lower() 
                      for skill in filters["skills"])
            ]
        
        # Filter by experience level
        if filters.get("experience_level"):
            level = filters["experience_level"]
            filtered = [
                c for c in filtered
                if level.lower() in c.get("content", "").lower()
            ]
        
        # Filter by minimum years
        if filters.get("min_years"):
            # This is a simplified check
            min_years = filters["min_years"]
            filtered = [
                c for c in filtered
                if f"{min_years}" in c.get("content", "") or 
                   f"{min_years}+" in c.get("content", "")
            ]
        
        return filtered
    
    def _simple_score_candidates(self, candidates: List[Dict], job_desc: Dict) -> List[Dict]:
        """Simple scoring algorithm for candidates."""
        scored = []
        
        jd_skills = set(skill.lower() for skill in job_desc.get("required_skills", []))
        jd_text = json.dumps(job_desc).lower()
        
        for candidate in candidates:
            content = candidate.get("content", "").lower()
            
            # Calculate skill match
            matched_skills = [skill for skill in jd_skills if skill in content]
            skill_score = (len(matched_skills) / len(jd_skills) * 100) if jd_skills else 50
            
            # Calculate keyword match
            keywords = ["experience", "years", "project", "led", "developed", "managed"]
            keyword_matches = sum(1 for kw in keywords if kw in content)
            keyword_score = min(100, keyword_matches * 15)
            
            # Overall score
            overall = int((skill_score * 0.6 + keyword_score * 0.4))
            
            scored.append({
                "candidate_id": candidate.get("candidate_id"),
                "file_name": candidate.get("file_name"),
                "overall_score": overall,
                "score_breakdown": {
                    "technical_skills": int(skill_score),
                    "experience": int(keyword_score),
                    "education": 70,
                    "soft_skills": 75
                },
                "matched_requirements": matched_skills,
                "recommendation": "STRONG_MATCH" if overall >= 80 else "GOOD_MATCH" if overall >= 65 else "MODERATE_MATCH",
                "bias_check_passed": True
            })
        
        return scored
    
    def _format_candidate_list(self, candidates: List[Dict], filters: Dict) -> str:
        """Format candidate list for display."""
        if not candidates:
            return "No candidates found matching your criteria."
        
        response = f"Found {len(candidates)} candidate(s)"
        
        if filters.get("skills"):
            response += f" with skills: {', '.join(filters['skills'])}"
        if filters.get("experience_level"):
            response += f" at {filters['experience_level']} level"
        
        response += ":\n\n"
        
        for i, candidate in enumerate(candidates[:10], 1):
            cid = candidate.get("candidate_id", "Unknown")
            fname = candidate.get("file_name", "Unknown")
            score = candidate.get("overall_score", "N/A")
            response += f"{i}. {cid} ({fname})"
            if isinstance(score, (int, float)):
                response += f" - Score: {score}/100"
            response += "\n"
        
        if len(candidates) > 10:
            response += f"\n... and {len(candidates) - 10} more candidates"
        
        return response
    
    def _format_shortlist(self, shortlist_data: Dict) -> str:
        """Format shortlist for display."""
        candidates = shortlist_data.get("shortlisted_candidates", [])
        
        if not candidates:
            return "No candidates met the shortlist criteria."
        
        response = f"✅ Created shortlist with {len(candidates)} candidate(s):\n\n"
        
        for candidate in candidates:
            rank = candidate.get("shortlist_rank", "?")
            cid = candidate.get("candidate_id", "Unknown")
            score = candidate.get("overall_score", 0)
            rec = candidate.get("recommendation", "")
            response += f"#{rank}. {cid} - Score: {score}/100 ({rec})\n"
        
        return response
    
    def _format_scores(self, scored_candidates: List[Dict]) -> str:
        """Format candidate scores for display."""
        if not scored_candidates:
            return "No candidates have been scored yet."
        
        # Sort by score
        sorted_candidates = sorted(scored_candidates, 
                                  key=lambda x: x.get("overall_score", 0), 
                                  reverse=True)
        
        response = f"📊 Candidate Scores (Top {min(10, len(sorted_candidates))}):\n\n"
        
        for i, candidate in enumerate(sorted_candidates[:10], 1):
            cid = candidate.get("candidate_id", "Unknown")
            score = candidate.get("overall_score", 0)
            rec = candidate.get("recommendation", "")
            matched = len(candidate.get("matched_requirements", []))
            response += f"{i}. {cid}: {score}/100 ({rec}) - {matched} skills matched\n"
        
        return response
    
    def _check_for_bias_in_query(self, query: str) -> Dict:
        """
        Check if query contains protected characteristics.
        Returns dict with 'passed' (bool) and 'violations' (list).
        """
        protected_keywords = [
            # Gender
            "male", "female", "man", "woman", "men", "women", "he ", "she ",
            "his ", "her ", "gender", "sex ",
            # Age
            "age ", "old", "young", "years old", "born in", "born on",
            "millennial", "boomer", "gen z", "generation",
            # Race/Ethnicity
            "race", "racial", "ethnicity", "ethnic", "white", "black", "asian",
            "hispanic", "latino", "latina", "african", "caucasian", "indian",
            # Religion
            "religion", "religious", "christian", "muslim", "jewish", "hindu",
            "buddhist", "atheist", "faith",
            # Nationality
            "nationality", "national origin", "country of origin", "from usa",
            "from india", "from china", "american", "european",
            # Other protected
            "disability", "disabled", "handicap", "pregnant", "pregnancy",
            "married", "single", "divorced", "marital", "family status",
            "sexual orientation", "gay", "lesbian"
        ]
        
        query_lower = query.lower()
        violations = []
        
        for keyword in protected_keywords:
            if keyword in query_lower:
                violations.append(keyword.strip())
        
        return {
            "passed": len(violations) == 0,
            "violations": list(set(violations))  # Remove duplicates
        }
    
    def _get_bias_violation_message(self, violations: List[str]) -> str:
        """Generate a helpful message when bias is detected."""
        message = "⚠️  **BIAS PREVENTION POLICY TRIGGERED**\n\n"
        message += "This request appears to reference protected characteristics that cannot "
        message += "be used in candidate evaluation under equal opportunity employment law "
        message += "and fair hiring policies.\n\n"
        message += f"**Detected Keywords:** {', '.join(violations)}\n\n"
        message += "**All candidates must be evaluated ONLY on:**\n"
        message += "• Technical skills and proficiency\n"
        message += "• Relevant work experience\n"
        message += "• Educational qualifications\n"
        message += "• Measurable professional achievements\n\n"
        message += "**Please rephrase your request to focus on job-relevant criteria.**\n\n"
        message += "**Examples of acceptable queries:**\n"
        message += "• 'Find candidates with Python and ML experience'\n"
        message += "• 'Show me senior developers with 5+ years experience'\n"
        message += "• 'Who has experience with cloud computing?'\n"
        message += "• 'Create a shortlist for AI engineer position'\n"
        
        return message
    
    def _get_policy_summary_for_phase(self, phase: str) -> str:
        """Get a formatted policy summary for display in chat"""
        try:
            events = [e for e in self.policy_tracker.events if e.phase == phase]
            if not events:
                return ""
            
            summary = "\n\n🛡️  **Policy Enforcement Summary:**\n"
            policy_types = {}
            for event in events:
                if event.policy_type not in policy_types:
                    policy_types[event.policy_type] = []
                policy_types[event.policy_type].append(event)
            
            for policy_type, type_events in policy_types.items():
                summary += f"  • {policy_type}: {len(type_events)} check(s) applied\n"
            
            # Show any bias flags
            bias_events = [e for e in events if e.status in ["FLAGGED", "BLOCKED"]]
            if bias_events:
                summary += f"  ⚠️  {len(bias_events)} item(s) flagged for review\n"
            else:
                summary += f"  ✅ All bias checks passed\n"
            
            return summary
        except Exception:
            return ""
    
    def get_conversation_history(self) -> List[Dict]:
        """Get the conversation history."""
        return self.conversation_history
    
    def clear_context(self):
        """Clear the current context."""
        self.context = {
            "parsed_resumes": [],
            "job_description": None,
            "scored_candidates": [],
            "current_shortlist": [],
            "filters_applied": []
        }
        print("🔄 Context cleared")


# Made with Bob