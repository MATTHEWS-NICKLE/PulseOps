# PulseOps Demo Guide

1. Start the platform with `docker compose up --build` (or run backend + frontend locally).
2. Open the UI and click **Engineer** on the Login page (`engineer@pulseops.io` / `PulseOpsEng!2026`).
3. Verify the **Overview** and **Dependency Map** show all 5 services (`User Service`, `Order Service`, `Payment Service`, `Inventory Service`, `PostgreSQL Primary`).
4. Open **Simulation Lab**, select **Payment Service Failure**, set intensity to `8/10`, and click **Start Simulation**.
5. Navigate to **Incident Center** to see the correlated incident automatically created.
6. Click **Root Cause Analysis** to review the ranked candidate (`Payment Service`), confidence score, supporting observations, and error logs.
7. Open **AI Assistant** and ask `"What caused the payment service incident?"` to see evidence-backed retrieval in deterministic fallback mode.
8. Return to the incident, assign it to yourself, add an investigation note, stop the simulation in **Simulation Lab**, and resolve the incident.
9. Visit **Reports** to verify TTA/TTR metrics and export the CSV report.
