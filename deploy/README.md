# Clear Air Window on AWS

The AWS version uses one HTTPS endpoint for the dashboard and API. API Gateway forwards requests to Python Lambda. The Lambda reads an encrypted settings object from a private S3 bucket. The public-facing URL requires HTTP Basic authentication with the username `team`. This is designed for a small demo.

## Provisioning

Use the region assigned to the AWS project in [AWS Settings](https://settings.aws.com/). The current target is Sydney (`ap-southeast-2`). Confirm the project can use CloudFormation, IAM roles, S3, Lambda, API Gateway and CloudWatch Logs. There is no need to turn on advanced features for the templates.

1. From the repository root, run `npm.cmd ci`, `npm.cmd run build`, `npm.cmd test` and `python deploy_demo.py package`. The last command prints the SHA-256 digest of the Lambda ZIP. Record it as the release ID.
2. Create the `clear-air-window-storage` CloudFormation stack from [storage.json](storage.json). Wait for CREATE_COMPLETE and read its Bucket output. Keep public access blocked.
3. Generate short-lived, regional virtual-hosted S3 PUT URLs scoped to `releases/<release ID>.zip` and `private/settings.json` in the new bucket. Sign the PUT requests without extra headers. Never paste these URLs into chat.
4. Run `python deploy_demo.py upload --bucket BUCKET_NAME` on the Windows machine with the saved OpenAQ key. Provide the URLs at the hidden prompts. The helper uploads the ZIP and a separate configuration object. It generates a random passcode, saves it with Windows DPAPI, and sends only a hash of the login along with the OpenAQ key in the private settings object. S3 encrypts both objects at rest. Anyone with administrative read access to the settings object can retrieve the key.
5. Create the `clear-air-window` stack from [app.json](app.json) with the Bucket output, ReleaseKey set to `releases/<release ID>.zip` and CAPABILITY_IAM. Wait for CREATE_COMPLETE and read the Url output.
6. Run `python deploy_demo.py verify --url HTTPS_URL` against that output. Check the site in a browser. Use `python deploy_demo.py passcode` only in a private terminal to reveal the login passcode. For a different AWS region, supply `--region` to both helper commands.

CloudFormation validation can be run with `cfn-lint --regions ap-southeast-2 --template deploy/app.json deploy/storage.json`. Deployment is separate from local server startup.

## Operation

- Rebuild the ZIP for revisions and update ReleaseKey in the application stack. Preserve the prior ZIP for rollback. The app caches settings for 60 seconds per warm Lambda environment.
- To rotate the OpenAQ key, replace the Windows copy with `python -m backend.credentials` and upload fresh settings. A private demo uses the same key across visitors.
- The browser sends location data to the hosted backend. The application does not persist precise starting coordinates to a database. The geocoder and map APIs still receive the queries or approximate areas described in the main README.
- API Gateway rate targets are five requests per second with a burst of twelve and one POST per second with a burst of three. Throttling does not cap spending. There is a 29-second Lambda timeout, so a slow map or station request may require retrying. CloudWatch log retention is seven days.
- To retire the demo, delete the application stack first. Confirm the correct private bucket and retain anything needed before removing the releases and settings. Then delete the storage stack. Review the account's billing dashboard for any remaining usage.
