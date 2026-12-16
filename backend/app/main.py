from fastapi import FastAPI, Depends
from app.core.database import get_db
from app.routers.auth import router as auth_router
from app.routers.auth import router as users_router
from app.routers.candidate_profile import router as candidate_profile_router
from app.routers.resumes import router as resumes_router
from app.routers.experiences import router as experiences_router
from app.routers.education import router as education_router
from app.routers.skills import router as skills_router
from app.routers.certifications import router as certifications_router
from app.routers.projects import router as projects_router
from app.routers.career_interest import router as career_interests_router
from app.routers.recruiter import router as recruiter_router
from app.routers.companycreate import router as company_router
from app.routers.jobs import router as jobs_router
from app.routers.job_discovery import router as job_discovery_router
from app.routers.applications import router as applications_router
from app.routers.interview import router as interviews_router
from app.routers.notifications import router as notifications_router 
from app.routers.resumes import router as resume_analysis_router
from app.core.auth import get_current_user
from app.core.auth import  require_role
from app.models.user import UserRole
from contextlib import asynccontextmanager
from app.services.ai.groq_client import create_groq_client
#from sqlalchemy import func, select
#from app.models.user import User
from app.models import User, CandidateProfile, Resume,Experience,Education,Skill,Certification,Project,CareerInterest,Company,RecruiterCompany,Job

@asynccontextmanager # start the application async resource lifecycle 
async def lifespan(app: FastAPI):
    # Application startup
    groq_client = create_groq_client() #application startup
    app.state.groq_client = groq_client # app.state stores the groq client object 

    try:
        yield
    finally:
        # Application shutdown
        await groq_client.close()
app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(candidate_profile_router)
app.include_router(resumes_router)
app.include_router(experiences_router)
app.include_router(education_router)
app.include_router(skills_router)
app.include_router(certifications_router)
app.include_router(projects_router)
app.include_router(career_interests_router)
app.include_router(recruiter_router)
app.include_router(company_router)
app.include_router(jobs_router)
app.include_router(job_discovery_router)
app.include_router(applications_router)
app.include_router(interviews_router)
app.include_router(notifications_router)
app.include_router(resume_analysis_router)
@app.get("/")
def root():
    return {"message": "Welcome to CareerFlow Backend!"}
'''@app.get("/test-auth")
def test_auth(current_user=Depends(get_current_user)):
    return current_use'''

'''@app.get("/test-recruiter")
def test_recruiter(
    current_user=Depends(require_role(UserRole.RECRUITER)),
):
    return {
        "message": "Recruiter access granted",
        "username": current_user.username,
        "role": current_user.role.value,
    }'''