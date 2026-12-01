"""
Agent 1: Resume Parser Agent
Uses Docling to extract text from PDF and DOCX resumes, then structures the data.
Powered by CUGA Framework with IBM WatsonX AI.
"""

import sys
import os
import json
from pathlib import Path
from typing import Optional

# Add cuga-agent to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "cuga-agent" / "src"))

from dotenv import load_dotenv
from langchain_core.tools import tool

# Load environment
load_dotenv(Path(__file__).parent.parent / ".env")

# ============================================================
# DOCLING RESUME PARSING TOOLS
# ============================================================

@tool
def parse_resume_pdf(file_path: str) -> str:
    """
    Parse a single PDF or DOCX resume using Docling and extract structured text content.
    
    Args:
        file_path: Absolute or relative path to the PDF or DOCX resume file
        
    Returns:
        JSON string with parsed resume content including raw text and metadata
    """
    try:
        from docling.document_converter import DocumentConverter
        
        path = Path(file_path)
        if not path.exists():
            return json.dumps({
                "success": False,
                "error": f"File not found: {file_path}",
                "file_path": file_path
            })
        
        if path.suffix.lower() not in ['.pdf', '.docx', '.doc']:
            return json.dumps({
                "success": False,
                "error": f"Unsupported file format: {path.suffix}. Supported: PDF, DOCX",
                "file_path": file_path
            })
        
        converter = DocumentConverter()
        result = converter.convert(str(path))
        
        # Extract markdown text from docling result
        markdown_text = result.document.export_to_markdown()
        
        return json.dumps({
            "success": True,
            "file_path": str(path.absolute()),
            "file_name": path.name,
            "candidate_id": path.stem,
            "content": markdown_text,
            "content_length": len(markdown_text),
            "format": path.suffix.lower()
        }, ensure_ascii=False)
        
    except ImportError:
        # Fallback: try to read PDF with basic text extraction
        return _fallback_parse(file_path)
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e),
            "file_path": file_path
        })


@tool
def parse_all_resumes(resumes_directory: str) -> str:
    """
    Parse all PDF and DOCX resume files in a directory using Docling.
    
    Args:
        resumes_directory: Path to directory containing resume files
        
    Returns:
        JSON string with list of all parsed resumes and summary statistics
    """
    try:
        dir_path = Path(resumes_directory)
        if not dir_path.exists():
            return json.dumps({
                "success": False,
                "error": f"Directory not found: {resumes_directory}"
            })
        
        # Find all resume files
        resume_files = []
        for ext in ['*.pdf', '*.docx', '*.doc']:
            resume_files.extend(dir_path.glob(ext))
        
        if not resume_files:
            return json.dumps({
                "success": False,
                "error": f"No PDF or DOCX files found in: {resumes_directory}",
                "directory": str(dir_path.absolute())
            })
        
        resume_files = sorted(resume_files)
        
        try:
            from docling.document_converter import DocumentConverter
            converter = DocumentConverter()
            use_docling = True
        except ImportError:
            use_docling = False
        
        parsed_resumes = []
        failed_resumes = []
        
        for resume_file in resume_files:
            try:
                if use_docling:
                    result = converter.convert(str(resume_file))
                    content = result.document.export_to_markdown()
                else:
                    content = _extract_text_fallback(resume_file)
                
                parsed_resumes.append({
                    "success": True,
                    "file_path": str(resume_file.absolute()),
                    "file_name": resume_file.name,
                    "candidate_id": resume_file.stem,
                    "content": content,
                    "content_length": len(content),
                    "format": resume_file.suffix.lower()
                })
                
            except Exception as e:
                failed_resumes.append({
                    "file_name": resume_file.name,
                    "error": str(e)
                })
        
        return json.dumps({
            "success": True,
            "total_files_found": len(resume_files),
            "successfully_parsed": len(parsed_resumes),
            "failed": len(failed_resumes),
            "parser_used": "docling" if use_docling else "fallback",
            "resumes": parsed_resumes,
            "failed_files": failed_resumes
        }, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e),
            "directory": resumes_directory
        })


@tool
def list_resume_files(resumes_directory: str) -> str:
    """
    List all resume files (PDF and DOCX) available in the resumes directory.
    
    Args:
        resumes_directory: Path to directory containing resume files
        
    Returns:
        JSON string with list of resume files and their metadata
    """
    try:
        dir_path = Path(resumes_directory)
        if not dir_path.exists():
            return json.dumps({
                "success": False,
                "error": f"Directory not found: {resumes_directory}"
            })
        
        resume_files = []
        for ext in ['*.pdf', '*.docx', '*.doc']:
            for f in dir_path.glob(ext):
                resume_files.append({
                    "file_name": f.name,
                    "file_path": str(f.absolute()),
                    "candidate_id": f.stem,
                    "format": f.suffix.lower(),
                    "size_kb": round(f.stat().st_size / 1024, 1)
                })
        
        resume_files.sort(key=lambda x: x['file_name'])
        
        return json.dumps({
            "success": True,
            "directory": str(dir_path.absolute()),
            "total_files": len(resume_files),
            "files": resume_files
        })
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e)
        })


@tool
def extract_candidate_info(parsed_resume_json: str) -> str:
    """
    Extract structured candidate information from parsed resume text.
    Identifies name, contact info, skills, experience, and education sections.
    
    Args:
        parsed_resume_json: JSON string from parse_resume_pdf tool
        
    Returns:
        JSON string with structured candidate profile
    """
    try:
        resume_data = json.loads(parsed_resume_json)
        
        if not resume_data.get("success"):
            return json.dumps({
                "success": False,
                "error": resume_data.get("error", "Invalid resume data")
            })
        
        content = resume_data.get("content", "")
        candidate_id = resume_data.get("candidate_id", "unknown")
        
        # Basic section extraction using text patterns
        sections = _extract_sections(content)
        
        return json.dumps({
            "success": True,
            "candidate_id": candidate_id,
            "file_name": resume_data.get("file_name", ""),
            "raw_content": content,
            "sections": sections,
            "content_length": len(content)
        }, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({
            "success": False,
            "error": str(e)
        })


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def _fallback_parse(file_path: str) -> str:
    """Fallback parser when docling is not available."""
    try:
        path = Path(file_path)
        content = _extract_text_fallback(path)
        return json.dumps({
            "success": True,
            "file_path": str(path.absolute()),
            "file_name": path.name,
            "candidate_id": path.stem,
            "content": content,
            "content_length": len(content),
            "format": path.suffix.lower(),
            "parser": "fallback"
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"success": False, "error": str(e), "file_path": file_path})


def _extract_text_fallback(file_path: Path) -> str:
    """Extract text from PDF using basic methods as fallback."""
    if file_path.suffix.lower() == '.pdf':
        try:
            import PyPDF2
            with open(file_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                text = ""
                for page in reader.pages:
                    text += page.extract_text() + "\n"
            return text
        except ImportError:
            pass
        
        try:
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                text = ""
                for page in pdf.pages:
                    text += (page.extract_text() or "") + "\n"
            return text
        except ImportError:
            pass
    
    elif file_path.suffix.lower() in ['.docx', '.doc']:
        try:
            import docx
            doc = docx.Document(str(file_path))
            return "\n".join([para.text for para in doc.paragraphs])
        except ImportError:
            pass
    
    return f"[Could not extract text from {file_path.name} - install docling, PyPDF2, or python-docx]"


def _extract_sections(content: str) -> dict:
    """Extract key sections from resume text."""
    content_lower = content.lower()
    lines = content.split('\n')
    
    sections = {
        "summary": "",
        "experience": "",
        "education": "",
        "skills": "",
        "certifications": ""
    }
    
    current_section = None
    section_content = []
    
    section_markers = {
        "summary": ["summary", "objective", "profile", "about"],
        "experience": ["experience", "employment", "work history", "career"],
        "education": ["education", "academic", "degree", "university"],
        "skills": ["skills", "technical skills", "competencies", "technologies"],
        "certifications": ["certifications", "certificates", "licenses", "credentials"]
    }
    
    for line in lines:
        line_lower = line.lower().strip()
        
        # Check if this line is a section header
        found_section = None
        for section, markers in section_markers.items():
            if any(marker in line_lower for marker in markers) and len(line_lower) < 50:
                found_section = section
                break
        
        if found_section:
            # Save previous section
            if current_section and section_content:
                sections[current_section] = "\n".join(section_content).strip()
            current_section = found_section
            section_content = []
        elif current_section:
            section_content.append(line)
    
    # Save last section
    if current_section and section_content:
        sections[current_section] = "\n".join(section_content).strip()
    
    return sections


# ============================================================
# RESUME PARSER AGENT CLASS
# ============================================================

class ResumeParserAgent:
    """
    Agent 1: Resume Parser Agent
    
    Responsibilities:
    - Parse PDF and DOCX resumes using Docling
    - Extract structured text content
    - List available resume files
    - Prepare parsed data for downstream agents
    """
    
    def __init__(self):
        """Initialize the Resume Parser Agent with CUGA and WatsonX."""
        from cuga import CugaAgent
        
        self.tools = [
            list_resume_files,
            parse_resume_pdf,
            parse_all_resumes,
            extract_candidate_info
        ]
        
        self.agent = CugaAgent(tools=self.tools)
        self.resumes_dir = os.getenv("RESUMES_DIRECTORY", "data/resumes")
        
        print("✅ Resume Parser Agent initialized")
        print(f"   Tools: {len(self.tools)}")
        print(f"   Resumes directory: {self.resumes_dir}")
    
    async def parse_all(self, thread_id: str = "parser-001") -> dict:
        """
        Parse all resumes in the configured directory.
        
        Returns:
            dict with parsed resumes data
        """
        task = (
            f"List all resume files in '{self.resumes_dir}', then parse all of them "
            f"using parse_all_resumes. Return the complete parsed data for all candidates."
        )
        
        print(f"\n📄 Resume Parser Agent: Parsing all resumes from {self.resumes_dir}")
        result = await self.agent.invoke(task, thread_id=thread_id)
        
        return {
            "agent": "ResumeParserAgent",
            "answer": result.answer,
            "thread_id": thread_id,
            "status": "success"
        }
    
    async def parse_single(self, file_path: str, thread_id: str = "parser-single") -> dict:
        """Parse a single resume file."""
        task = f"Parse the resume at '{file_path}' and extract all candidate information."
        result = await self.agent.invoke(task, thread_id=thread_id)
        return {"agent": "ResumeParserAgent", "answer": result.answer, "status": "success"}


# ============================================================
# STANDALONE PARSING FUNCTIONS (used by orchestrator)
# ============================================================

def parse_resumes_direct(resumes_dir: str) -> list:
    """
    Directly parse all resumes without going through the agent.
    Returns list of parsed resume dicts for use by other agents.
    """
    dir_path = Path(resumes_dir)
    if not dir_path.is_absolute():
        # Make relative to the hr-screening-agent directory
        base_dir = Path(__file__).parent.parent
        dir_path = base_dir / resumes_dir
    
    resume_files = []
    for ext in ['*.pdf', '*.docx', '*.doc']:
        resume_files.extend(dir_path.glob(ext))
    
    resume_files = sorted(resume_files)
    
    try:
        from docling.document_converter import DocumentConverter
        converter = DocumentConverter()
        use_docling = True
    except ImportError:
        use_docling = False
    
    parsed = []
    for resume_file in resume_files:
        try:
            if use_docling:
                result = converter.convert(str(resume_file))
                content = result.document.export_to_markdown()
            else:
                content = _extract_text_fallback(resume_file)
            
            parsed.append({
                "success": True,
                "file_path": str(resume_file.absolute()),
                "file_name": resume_file.name,
                "candidate_id": resume_file.stem,
                "content": content,
                "content_length": len(content)
            })
        except Exception as e:
            parsed.append({
                "success": False,
                "file_name": resume_file.name,
                "candidate_id": resume_file.stem,
                "error": str(e),
                "content": ""
            })
    
    return parsed


if __name__ == "__main__":
    import asyncio
    
    async def test():
        agent = ResumeParserAgent()
        result = await agent.parse_all()
        print(f"\nResult: {result['answer'][:500]}...")
    
    asyncio.run(test())
