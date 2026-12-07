"""Sample applications so the dashboard has data on first run."""

from .models import LoanApplicationCreate

SAMPLE_APPLICATIONS = [
    LoanApplicationCreate(
        applicant_name="Maya Thompson",
        loan_amount=18_000,
        term_months=48,
        annual_income=92_000,
        monthly_debt=450,
        credit_score=752,
        purpose="auto",
        documents=["id_proof", "income_proof"],
    ),
    LoanApplicationCreate(
        applicant_name="Daniel Ortiz",
        loan_amount=35_000,
        term_months=60,
        annual_income=58_000,
        monthly_debt=1_350,
        credit_score=661,
        purpose="debt consolidation",
        documents=["id_proof", "income_proof", "bank_statements"],
    ),
    LoanApplicationCreate(
        applicant_name="Priya Shah",
        loan_amount=72_000,
        term_months=84,
        annual_income=135_000,
        monthly_debt=900,
        credit_score=781,
        purpose="home improvement",
        documents=["id_proof", "income_proof", "bank_statements"],
    ),
    LoanApplicationCreate(
        applicant_name="Kevin Brooks",
        loan_amount=12_000,
        term_months=36,
        annual_income=41_000,
        monthly_debt=600,
        credit_score=598,
        purpose="personal",
        documents=["id_proof", "income_proof"],
    ),
]
