# Deployment Runbook

This runbook describes a cautious deployment and rollback process for the example service.

## Release deployment

Before starting, confirm that the release artifact has passed review and that the change window is open. Check the service dashboard for existing incidents, then announce the deployment to the operations channel. Record the current release identifier so the previous version can be restored quickly if needed.

Build the release from the approved commit and verify the artifact checksum. Deploy to one instance first and wait for its readiness check to pass. Review application logs and the error rate before continuing. If the first instance is healthy, deploy to the remaining instances in small batches and pause between batches to watch for changes in latency or errors.

## Rollback

Start a rollback when the new release causes persistent errors, failed readiness checks, or a clear increase in latency. Tell the operations channel that rollback has started and record the affected release identifier. Keep the incident owner informed while each action is taken.

### Rollback steps

1. Stop sending new traffic to instances running the affected release. Confirm that healthy instances still serve requests before continuing.
2. Select the last known good release identifier from the deployment record. Verify that its artifact is available and that its checksum matches the recorded value.
3. Deploy the previous release to one instance. Wait for the readiness check, then send a small amount of traffic to that instance.
4. Check the application logs, error rate, and latency. If the instance is healthy, continue restoring the previous release to the remaining instances in small batches.
5. Pause after each batch and confirm that service health remains stable. If the rollback introduces a new failure, stop the rollout and ask the incident owner to review the state.
6. Once all instances run the previous release, restore normal traffic and verify the service dashboard and key user flows.
7. Record the start and end times, the release identifiers, the observed symptoms, and the actions taken. Keep the affected artifact available for later investigation.
8. Notify the operations channel when service is stable. Create a follow-up task to investigate the release failure and update this runbook if the procedure needs clarification.
9. Do not delete deployment logs or incident notes during the rollback. Preserve them so the team can compare the failed release with the restored version.
10. If a database change was part of the release, follow the documented database recovery procedure and confirm compatibility before restarting application instances.
11. Ask a second operator to verify the final release identifier and health checks. Record who performed the verification in the incident notes.
12. Monitor the service for at least fifteen minutes after recovery. Escalate if errors return, and keep the incident open until the owner confirms normal operation.

## Post-deployment checks

After a successful deployment or rollback, confirm that the service is accepting requests and that background jobs are completing. Update the deployment record with the final release identifier and link the incident notes when a rollback was needed.
