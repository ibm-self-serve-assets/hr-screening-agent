"""
Generate 10 Sample Resumes as PDF files for HR Screening Agent Testing
Uses reportlab to create realistic, diverse resumes for AI Engineer and Product Manager roles
"""

import os
from pathlib import Path

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib.enums import TA_LEFT, TA_CENTER
except ImportError:
    print("reportlab not installed. Run: pip install reportlab")
    exit(1)

OUTPUT_DIR = Path(__file__).parent / "data" / "resumes"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CANDIDATES = [
    {
        "filename": "resume_01_alex_chen.pdf",
        "name": "Alex Chen",
        "contact": "alex.chen@email.com | (415) 555-0101 | San Francisco, CA | linkedin.com/in/alexchen",
        "summary": "Senior AI/ML Engineer with 7 years of experience building production-grade machine learning systems. Expert in deep learning, NLP, and MLOps. Led teams of 5+ engineers at top tech companies. Passionate about responsible AI and scalable model deployment.",
        "experience": [
            {
                "title": "Senior AI Engineer", "company": "OpenAI (Contract)", "dates": "2022 – Present",
                "bullets": [
                    "Designed and deployed fine-tuned LLM pipelines serving 10M+ daily requests",
                    "Built RAG systems reducing hallucination by 40%",
                    "Led MLOps infrastructure migration to Kubernetes, cutting deployment time by 60%",
                    "Mentored 4 junior engineers on ML best practices"
                ]
            },
            {
                "title": "ML Engineer", "company": "Google DeepMind", "dates": "2019 – 2022",
                "bullets": [
                    "Developed transformer-based models for code generation",
                    "Implemented distributed training on 256 TPU pods using JAX",
                    "Published 2 papers on efficient attention mechanisms (NeurIPS 2021)"
                ]
            }
        ],
        "education": "M.S. Computer Science (AI) – Stanford University, 2019\nB.S. Computer Science – UC Berkeley, 2017",
        "skills": "Python, PyTorch, TensorFlow, JAX, Kubernetes, Docker, AWS SageMaker, MLflow, LangChain, Hugging Face, SQL, Spark",
        "certifications": "AWS Certified Machine Learning Specialty | Google Professional ML Engineer"
    },
    {
        "filename": "resume_02_priya_sharma.pdf",
        "name": "Priya Sharma",
        "contact": "priya.sharma@email.com | (212) 555-0202 | New York, NY | github.com/priyasharma-ml",
        "summary": "AI Research Scientist with 5 years of experience in NLP and computer vision. PhD in Machine Learning with 8 peer-reviewed publications. Experience building AI products from research prototype to production at scale.",
        "experience": [
            {
                "title": "AI Research Scientist", "company": "Meta AI Research", "dates": "2021 – Present",
                "bullets": [
                    "Developed multimodal AI models combining vision and language understanding",
                    "Built content moderation system processing 500M posts/day with 99.2% accuracy",
                    "Led research on bias detection and fairness in large language models",
                    "Collaborated with product teams to ship AI features to 3B+ users"
                ]
            },
            {
                "title": "ML Research Engineer", "company": "IBM Research", "dates": "2019 – 2021",
                "bullets": [
                    "Designed NLP pipelines for enterprise document understanding",
                    "Contributed to WatsonX AI platform development",
                    "Reduced model inference latency by 35% through quantization"
                ]
            }
        ],
        "education": "Ph.D. Machine Learning – Carnegie Mellon University, 2019\nB.Tech Computer Science – IIT Bombay, 2014",
        "skills": "Python, PyTorch, Transformers, BERT, GPT, Computer Vision, OpenCV, Scikit-learn, Kubernetes, GCP, BigQuery",
        "certifications": "Google Professional Data Engineer | Deep Learning Specialization (Coursera)"
    },
    {
        "filename": "resume_03_marcus_johnson.pdf",
        "name": "Marcus Johnson",
        "contact": "marcus.j@email.com | (312) 555-0303 | Chicago, IL | linkedin.com/in/marcusjohnson",
        "summary": "Senior Product Manager with 8 years of experience leading AI/ML product development at Fortune 500 companies. Track record of launching 10+ successful products with combined revenue impact of $50M+. Strong technical background bridging engineering and business.",
        "experience": [
            {
                "title": "Senior Product Manager – AI Platform", "company": "Salesforce", "dates": "2020 – Present",
                "bullets": [
                    "Owned product roadmap for Einstein AI platform used by 150,000+ customers",
                    "Launched AI-powered CRM features increasing user engagement by 45%",
                    "Managed cross-functional team of 20 engineers, designers, and data scientists",
                    "Drove $15M ARR growth through strategic AI feature prioritization"
                ]
            },
            {
                "title": "Product Manager – Data Products", "company": "LinkedIn", "dates": "2016 – 2020",
                "bullets": [
                    "Built LinkedIn's job recommendation engine serving 800M+ members",
                    "Increased job application conversion rate by 28% through ML personalization",
                    "Defined product requirements for talent intelligence features"
                ]
            }
        ],
        "education": "MBA – Kellogg School of Management, Northwestern University, 2016\nB.S. Computer Science – University of Michigan, 2013",
        "skills": "Product Strategy, Roadmap Planning, Agile/Scrum, SQL, Python (basic), A/B Testing, JIRA, Figma, Tableau, Stakeholder Management",
        "certifications": "Certified Scrum Product Owner (CSPO) | Google Analytics Certified"
    },
    {
        "filename": "resume_04_sarah_kim.pdf",
        "name": "Sarah Kim",
        "contact": "sarah.kim@email.com | (206) 555-0404 | Seattle, WA | github.com/sarahkim-ai",
        "summary": "Full-Stack AI Engineer with 4 years of experience building end-to-end AI applications. Expertise in LLM integration, API development, and cloud-native architectures. Passionate about making AI accessible through great developer experiences.",
        "experience": [
            {
                "title": "AI Software Engineer", "company": "Amazon Web Services", "dates": "2022 – Present",
                "bullets": [
                    "Built Bedrock API integrations enabling 5,000+ enterprise customers to use foundation models",
                    "Developed serverless AI pipelines using Lambda, SageMaker, and Step Functions",
                    "Created developer SDKs for LLM integration (Python, JavaScript, Java)",
                    "Reduced API latency by 50% through caching and batching optimizations"
                ]
            },
            {
                "title": "Software Engineer – ML Platform", "company": "Stripe", "dates": "2020 – 2022",
                "bullets": [
                    "Built fraud detection ML pipeline processing $1T+ in annual transactions",
                    "Implemented real-time feature engineering with Apache Kafka and Flink",
                    "Developed model monitoring dashboards for production ML systems"
                ]
            }
        ],
        "education": "B.S. Computer Science – University of Washington, 2020",
        "skills": "Python, JavaScript, TypeScript, React, FastAPI, AWS (Lambda, SageMaker, Bedrock), Docker, Kubernetes, PostgreSQL, Redis, LangChain",
        "certifications": "AWS Solutions Architect Professional | AWS Machine Learning Specialty"
    },
    {
        "filename": "resume_05_david_okonkwo.pdf",
        "name": "David Okonkwo",
        "contact": "david.okonkwo@email.com | (415) 555-0505 | Austin, TX | linkedin.com/in/davidokonkwo",
        "summary": "Product Manager with 6 years of experience in B2B SaaS and AI products. Proven ability to define product vision, execute go-to-market strategies, and grow products from 0 to 1. Strong data-driven approach with expertise in user research and product analytics.",
        "experience": [
            {
                "title": "Product Manager – AI Features", "company": "HubSpot", "dates": "2021 – Present",
                "bullets": [
                    "Launched AI content generation tools adopted by 200,000+ marketing teams",
                    "Defined and shipped 3 major product releases per quarter using agile methodology",
                    "Conducted 50+ user interviews to inform product decisions and reduce churn by 20%",
                    "Collaborated with ML team to integrate GPT-4 into CRM workflows"
                ]
            },
            {
                "title": "Associate Product Manager", "company": "Zendesk", "dates": "2018 – 2021",
                "bullets": [
                    "Owned customer support AI chatbot product with 95% CSAT score",
                    "Grew feature adoption from 15% to 68% through UX improvements",
                    "Managed product backlog and sprint planning for team of 8 engineers"
                ]
            }
        ],
        "education": "B.S. Business Administration (Information Systems) – UT Austin, 2018",
        "skills": "Product Management, User Research, A/B Testing, SQL, Mixpanel, Amplitude, JIRA, Confluence, Figma, Agile, OKRs, Go-to-Market Strategy",
        "certifications": "Product Management Certificate – Product School | Pragmatic Marketing Certified"
    },
    {
        "filename": "resume_06_emily_rodriguez.pdf",
        "name": "Emily Rodriguez",
        "contact": "emily.rodriguez@email.com | (617) 555-0606 | Boston, MA | github.com/emilyrodriguez",
        "summary": "Machine Learning Engineer with 3 years of experience specializing in NLP and conversational AI. Strong foundation in deep learning research with hands-on production experience. Open-source contributor with 2,000+ GitHub stars.",
        "experience": [
            {
                "title": "ML Engineer – NLP", "company": "Anthropic", "dates": "2023 – Present",
                "bullets": [
                    "Fine-tuned Claude models for enterprise use cases in legal and healthcare domains",
                    "Built evaluation frameworks for LLM safety and alignment testing",
                    "Developed prompt engineering tools reducing token usage by 30%",
                    "Contributed to Constitutional AI research implementation"
                ]
            },
            {
                "title": "Junior ML Engineer", "company": "Hugging Face", "dates": "2021 – 2023",
                "bullets": [
                    "Maintained and improved 50+ open-source NLP model implementations",
                    "Built model inference optimization tools (ONNX, TensorRT)",
                    "Created tutorials and documentation used by 100,000+ developers"
                ]
            }
        ],
        "education": "M.S. Artificial Intelligence – MIT, 2021\nB.S. Mathematics & Computer Science – Boston University, 2019",
        "skills": "Python, PyTorch, Transformers, ONNX, TensorRT, FastAPI, Docker, GCP, Vertex AI, LangChain, LlamaIndex, Weights & Biases",
        "certifications": "Deep Learning Specialization – Coursera | TensorFlow Developer Certificate"
    },
    {
        "filename": "resume_07_james_wilson.pdf",
        "name": "James Wilson",
        "contact": "james.wilson@email.com | (404) 555-0707 | Atlanta, GA | linkedin.com/in/jameswilson-pm",
        "summary": "Senior Product Manager with 10 years of experience across consumer and enterprise products. Expertise in AI-powered products, platform strategy, and international expansion. Led products used by 50M+ users globally. Strong communicator and team builder.",
        "experience": [
            {
                "title": "Director of Product – AI & Automation", "company": "ServiceNow", "dates": "2019 – Present",
                "bullets": [
                    "Led product strategy for AI-powered IT automation platform ($200M revenue line)",
                    "Managed team of 5 PMs and drove 3x YoY growth in AI feature adoption",
                    "Launched Now Intelligence platform integrating ML into 500+ enterprise workflows",
                    "Established product-led growth motion increasing self-serve revenue by 40%"
                ]
            },
            {
                "title": "Senior Product Manager", "company": "Microsoft", "dates": "2014 – 2019",
                "bullets": [
                    "Owned Cortana AI assistant features for Windows 10 (500M+ devices)",
                    "Drove international expansion to 15 new markets",
                    "Collaborated with Azure AI team on enterprise AI product integrations"
                ]
            }
        ],
        "education": "MBA – Harvard Business School, 2014\nB.S. Electrical Engineering – Georgia Tech, 2011",
        "skills": "Product Strategy, P&L Management, Enterprise Sales, Agile, SQL, Tableau, Salesforce, JIRA, Executive Communication, Team Leadership",
        "certifications": "Certified Product Manager – AIPMM | Six Sigma Green Belt"
    },
    {
        "filename": "resume_08_nina_patel.pdf",
        "name": "Nina Patel",
        "contact": "nina.patel@email.com | (650) 555-0808 | Palo Alto, CA | github.com/ninapatel-ai",
        "summary": "AI Platform Engineer with 5 years of experience building scalable ML infrastructure. Expert in distributed systems, model serving, and AI observability. Open-source contributor to MLflow and Ray projects.",
        "experience": [
            {
                "title": "Senior AI Platform Engineer", "company": "Databricks", "dates": "2021 – Present",
                "bullets": [
                    "Built MLflow model registry serving 10,000+ enterprise ML models",
                    "Designed distributed training infrastructure on Apache Spark and Ray",
                    "Implemented AI governance and model lineage tracking for compliance",
                    "Reduced model training costs by 45% through spot instance optimization"
                ]
            },
            {
                "title": "ML Infrastructure Engineer", "company": "Uber", "dates": "2019 – 2021",
                "bullets": [
                    "Maintained Michelangelo ML platform processing 10M+ predictions/second",
                    "Built feature store enabling 200+ ML models to share real-time features",
                    "Implemented A/B testing framework for ML model experiments"
                ]
            }
        ],
        "education": "M.S. Computer Science (Distributed Systems) – University of Illinois, 2019\nB.E. Computer Engineering – University of Mumbai, 2017",
        "skills": "Python, Scala, Apache Spark, Ray, MLflow, Kubernetes, Terraform, AWS, GCP, PostgreSQL, Redis, Kafka, Prometheus, Grafana",
        "certifications": "Certified Kubernetes Administrator (CKA) | AWS DevOps Engineer Professional"
    },
    {
        "filename": "resume_09_carlos_mendez.pdf",
        "name": "Carlos Mendez",
        "contact": "carlos.mendez@email.com | (305) 555-0909 | Miami, FL | linkedin.com/in/carlosmendez",
        "summary": "Product Manager with 2 years of PM experience and strong technical background in software engineering. Bilingual (English/Spanish) with experience in Latin American markets. Passionate about building AI products that solve real-world problems.",
        "experience": [
            {
                "title": "Product Manager – Developer Tools", "company": "Twilio", "dates": "2022 – Present",
                "bullets": [
                    "Launched AI-powered SMS and voice automation features for 300,000+ developers",
                    "Defined API product requirements working closely with engineering teams",
                    "Grew developer adoption by 35% through improved onboarding and documentation",
                    "Led expansion of AI features to Latin American markets"
                ]
            },
            {
                "title": "Software Engineer", "company": "Twilio", "dates": "2019 – 2022",
                "bullets": [
                    "Built backend APIs for communication platform (Node.js, Python)",
                    "Developed ML-based spam detection reducing fraudulent messages by 70%",
                    "Transitioned to PM role after demonstrating product thinking and leadership"
                ]
            }
        ],
        "education": "B.S. Computer Science – University of Florida, 2019",
        "skills": "Product Management, API Design, SQL, Python, JavaScript, Agile, User Research, Mixpanel, JIRA, Figma, Spanish (Fluent)",
        "certifications": "Product Management Fundamentals – LinkedIn Learning | AWS Cloud Practitioner"
    },
    {
        "filename": "resume_10_aisha_thompson.pdf",
        "name": "Aisha Thompson",
        "contact": "aisha.thompson@email.com | (202) 555-1010 | Washington, DC | github.com/aishathompson",
        "summary": "AI Ethics and Responsible AI Engineer with 4 years of experience. Specializes in bias detection, fairness metrics, and AI governance frameworks. Combines technical ML expertise with policy knowledge to build trustworthy AI systems.",
        "experience": [
            {
                "title": "Responsible AI Engineer", "company": "Google", "dates": "2022 – Present",
                "bullets": [
                    "Developed bias detection tools for Google's AI products used by 1B+ users",
                    "Built fairness evaluation frameworks for hiring, lending, and healthcare AI",
                    "Collaborated with policy teams on AI governance and regulatory compliance",
                    "Published internal guidelines on responsible AI development adopted company-wide"
                ]
            },
            {
                "title": "ML Engineer – Trust & Safety", "company": "Twitter/X", "dates": "2020 – 2022",
                "bullets": [
                    "Built ML models for content moderation and misinformation detection",
                    "Implemented algorithmic fairness audits across recommendation systems",
                    "Reduced demographic disparities in content moderation by 25%"
                ]
            }
        ],
        "education": "M.S. Computer Science (AI Ethics) – Georgetown University, 2020\nB.S. Computer Science & Sociology – Howard University, 2018",
        "skills": "Python, PyTorch, Fairlearn, AI Fairness 360, Scikit-learn, TensorFlow, SQL, Tableau, Policy Analysis, Technical Writing",
        "certifications": "Responsible AI Certification – MIT | AI Ethics Certificate – Oxford"
    }
]


def create_styles():
    """Create custom paragraph styles for the resume."""
    styles = getSampleStyleSheet()

    name_style = ParagraphStyle(
        'NameStyle',
        parent=styles['Normal'],
        fontSize=20,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#1a1a2e'),
        alignment=TA_CENTER,
        spaceAfter=4
    )

    contact_style = ParagraphStyle(
        'ContactStyle',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        textColor=colors.HexColor('#4a4a6a'),
        alignment=TA_CENTER,
        spaceAfter=8
    )

    section_header_style = ParagraphStyle(
        'SectionHeader',
        parent=styles['Normal'],
        fontSize=11,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#1a1a2e'),
        spaceBefore=10,
        spaceAfter=4
    )

    body_style = ParagraphStyle(
        'BodyStyle',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        textColor=colors.HexColor('#333333'),
        spaceAfter=3,
        leading=13
    )

    job_title_style = ParagraphStyle(
        'JobTitle',
        parent=styles['Normal'],
        fontSize=10,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#2c3e50'),
        spaceAfter=1
    )

    company_style = ParagraphStyle(
        'CompanyStyle',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica-Oblique',
        textColor=colors.HexColor('#555577'),
        spaceAfter=3
    )

    bullet_style = ParagraphStyle(
        'BulletStyle',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica',
        textColor=colors.HexColor('#333333'),
        leftIndent=15,
        spaceAfter=2,
        leading=12
    )

    return {
        'name': name_style,
        'contact': contact_style,
        'section_header': section_header_style,
        'body': body_style,
        'job_title': job_title_style,
        'company': company_style,
        'bullet': bullet_style
    }


def build_resume_pdf(candidate: dict, output_path: Path):
    """Build a single resume PDF from candidate data."""
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch
    )

    styles = create_styles()
    story = []

    # Name
    story.append(Paragraph(candidate['name'], styles['name']))

    # Contact
    story.append(Paragraph(candidate['contact'], styles['contact']))

    # Divider
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1a1a2e')))
    story.append(Spacer(1, 6))

    # Professional Summary
    story.append(Paragraph("PROFESSIONAL SUMMARY", styles['section_header']))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cccccc')))
    story.append(Spacer(1, 4))
    story.append(Paragraph(candidate['summary'], styles['body']))
    story.append(Spacer(1, 6))

    # Work Experience
    story.append(Paragraph("WORK EXPERIENCE", styles['section_header']))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cccccc')))
    story.append(Spacer(1, 4))

    for exp in candidate['experience']:
        story.append(Paragraph(exp['title'], styles['job_title']))
        story.append(Paragraph(f"{exp['company']}  |  {exp['dates']}", styles['company']))
        for bullet in exp['bullets']:
            story.append(Paragraph(f"• {bullet}", styles['bullet']))
        story.append(Spacer(1, 5))

    # Education
    story.append(Paragraph("EDUCATION", styles['section_header']))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cccccc')))
    story.append(Spacer(1, 4))
    for line in candidate['education'].split('\n'):
        story.append(Paragraph(line, styles['body']))
    story.append(Spacer(1, 6))

    # Skills
    story.append(Paragraph("TECHNICAL SKILLS", styles['section_header']))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cccccc')))
    story.append(Spacer(1, 4))
    story.append(Paragraph(candidate['skills'], styles['body']))
    story.append(Spacer(1, 6))

    # Certifications
    story.append(Paragraph("CERTIFICATIONS", styles['section_header']))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cccccc')))
    story.append(Spacer(1, 4))
    story.append(Paragraph(candidate['certifications'], styles['body']))

    doc.build(story)


def generate_all_resumes():
    """Generate all 10 sample resume PDFs."""
    print("=" * 60)
    print("Generating 10 Sample Resume PDFs")
    print("=" * 60)

    success_count = 0
    for i, candidate in enumerate(CANDIDATES, 1):
        output_path = OUTPUT_DIR / candidate['filename']
        try:
            build_resume_pdf(candidate, output_path)
            print(f"  [{i:02d}/10] Created: {candidate['filename']} ({candidate['name']})")
            success_count += 1
        except Exception as e:
            print(f"  [{i:02d}/10] FAILED: {candidate['filename']} - {e}")

    print("=" * 60)
    print(f"Done! {success_count}/10 resumes generated in: {OUTPUT_DIR}")
    print("=" * 60)
    return success_count


if __name__ == "__main__":
    generate_all_resumes()