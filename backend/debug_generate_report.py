import asyncio
from dotenv import load_dotenv
load_dotenv()

from app.services.report_service import generate_feedback_report
from app.services.pdf_service import create_feedback_report_pdf

async def main():
    try:
        report, feedback = await generate_feedback_report(
            '823b3bec-91df-47e8-8fa4-c238f7403e54',
            'test@example.com'
        )
        print('REPORT:', report)
        print('FEEDBACK:', feedback)

        pdf_bytes = create_feedback_report_pdf(feedback, report)
        with open('debug_feedback_report.pdf', 'wb') as f:
            f.write(pdf_bytes)
        print('PDF successfully written to debug_feedback_report.pdf')
    except Exception as exc:
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(main())
