from fastapi import APIRouter, Depends, Response, HTTPException
from app.services import report_service, auth_service
from app.services import pdf_service
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/summary")
async def get_summary_report(current_user = Depends(auth_service.get_current_user)):
    """Generate or retrieve a synthesized report of recent analyses."""
    return await report_service.get_summary()


@router.get("/summary/pdf")
async def get_summary_pdf(current_user = Depends(auth_service.get_current_user)):
    """Return a PDF version of the summary report."""
    summary = await report_service.get_summary()
    issues = summary.get("top_issues")
    pdf_bytes = pdf_service.create_summary_pdf(summary, issues)
    return Response(content=pdf_bytes, media_type="application/pdf")

@router.get("/region")
async def report_by_region(current_user = Depends(auth_service.get_current_user)):
    return await report_service.by_region()

@router.get("/period")
async def report_by_period(start_date: str = None, end_date: str = None, current_user = Depends(auth_service.get_current_user)):
    return await report_service.by_period(start_date, end_date)

@router.get("/severity")
async def report_by_severity(current_user = Depends(auth_service.get_current_user)):
    return await report_service.by_severity()

@router.get("/production", tags=["production"])
async def production_data(current_user = Depends(auth_service.get_current_user)):
    """Endpoint requested: /api/production"""
    return await report_service.production_impact()

@router.get("/commercial", tags=["commercial"])
async def commercial_data(current_user = Depends(auth_service.get_current_user)):
    """Endpoint requested: /api/commercial"""
    return await report_service.commercial_summary()

@router.get("/production-impact")
async def report_production_impact(current_user = Depends(auth_service.get_current_user)):
    return await report_service.production_impact()


@router.post("/generate-report", tags=["rag"])
async def generate_dynamic_report(
    payload: dict,
    current_user = Depends(auth_service.get_current_user)
):
    """Génération de rapport RAG à partir des feedbacks historiques + nouveaux."""
    from fastapi.responses import JSONResponse
    import traceback

    try:
        feedback_id = payload.get("feedback_id")
        if not feedback_id:
            raise HTTPException(status_code=400, detail="feedback_id est requis pour générer un rapport")

        report_obj, feedback_data = await report_service.generate_feedback_report(
            feedback_id,
            getattr(current_user, "email", "anonyme")
        )

        pdf_bytes = pdf_service.create_feedback_report_pdf(feedback_data, report_obj)
        return Response(content=pdf_bytes, media_type='application/pdf', headers={
            'Content-Disposition': f'attachment; filename="rapport-{feedback_id}.pdf"'
        })

    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger = logging.getLogger(__name__)
        tb = traceback.format_exc()
        logger.error(f"Erreur lors de la génération du rapport: {exc}\n{tb}")
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Erreur interne lors de la génération du rapport",
                "error": str(exc),
                "traceback": tb.splitlines()[-5:]  # utile en diagnostic sans tout exposer
            }
        )
