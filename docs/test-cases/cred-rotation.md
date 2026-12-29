# Credential Rotation Test Cases

- [Credential Rotation Test Cases](#credential-rotation-test-cases)
  - [TC-005-001: Update credential from pipeline parameter](#tc-005-001-update-credential-from-pipeline-parameter)
  - [TC-005-002: Update credential from deployment parameter](#tc-005-002-update-credential-from-deployment-parameter)
  - [TC-005-003: Update credentials from multiple rotation items](#tc-005-003-update-credentials-from-multiple-rotation-items)
  - [TC-005-004: Reject affected credential update](#tc-005-004-reject-affected-credential-update)
  - [TC-005-005: Update affected credentials in force mode](#tc-005-005-update-affected-credentials-in-force-mode)
  - [TC-005-006: Rotate target when no affected parameters exist](#tc-005-006-rotate-target-when-no-affected-parameters-exist)
  - [TC-005-007: Plaintext payload with encryption enabled](#tc-005-007-plaintext-payload-with-encryption-enabled)
  - [TC-005-008: Encrypted payload with encryption enabled](#tc-005-008-encrypted-payload-with-encryption-enabled)
  - [TC-005-009: Plaintext payload with encryption disabled](#tc-005-009-plaintext-payload-with-encryption-disabled)
  - [TC-005-010: Encrypted payload with encryption disabled](#tc-005-010-encrypted-payload-with-encryption-disabled)

This describes test cases for the [Credential Rotation](/docs/features/cred-rotation.md) feature.

## TC-005-001: Update credential from pipeline parameter

**Status:** New

**Description:**
Verify that a Namespace-level sensitive parameter in `e2eParameters` is rotated through the `pipeline` context when
no other parameter references the same credential. Covers
[UC-CR-TPR-1](/docs/use-cases/credential-rotation.md#uc-cr-tpr-1-update-credential-from-pipeline-parameter).

> [!NOTE]
> The scenario named `UC-CR-TPR-1` in `cucumber_tests/features/credential-rotation.feature` checks a dry run with
> affected parameters, not this use case. When no affected parameters exist, `run_cred_rotation()` fails with
> "No affected parameters found". The `xfail_cr_no_affected_rotation` marker in `cucumber_tests/conftest.py`
> records this defect.

**Test Data:**

None. The case is not automated.

**Pre-requisites:**

1. The Environment Instance contains a Namespace with `name` matching `<namespace-name>`.
2. The Namespace contains a sensitive parameter in `e2eParameters` linked via the `cred` macro.
3. The referenced Credential exists in the Environment Credentials file or in a Shared Credentials file.
4. No other parameter references the same `cred-id` and credential field.
5. `CRED_ROTATION_PAYLOAD` contains one `rotation_items` entry for the Namespace-level `pipeline` context:

   ```json
   {
     "rotation_items": [
       {
         "namespace": "<namespace-name>",
         "context": "pipeline",
         "parameter_key": "<parameter-key>",
         "parameter_value": "<new-value>"
       }
     ]
   }
   ```

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<json-in-string>`
- `CRED_ROTATION_FORCE`: `false`

**Expected Results:**

- The credential value linked to the target parameter is updated to `<new-value>`.
- The `credential_rotation` step completes with success status.

## TC-005-002: Update credential from deployment parameter

**Status:** New

**Description:**
Verify that an Application-level sensitive parameter in `deployParameters` is rotated through the `deployment`
context when no other parameter references the same credential. Covers
[UC-CR-TPR-2](/docs/use-cases/credential-rotation.md#uc-cr-tpr-2-update-credential-from-deployment-parameter).

> [!NOTE]
> The scenario named `UC-CR-TPR-2` in `cucumber_tests/features/credential-rotation.feature` checks a dry run with
> affected parameters, not this use case. The defect described in
> [TC-005-001](#tc-005-001-update-credential-from-pipeline-parameter) applies here too.

**Test Data:**

None. The case is not automated.

**Pre-requisites:**

1. The Environment Instance contains a Namespace with `name` matching `<namespace-name>`.
2. The Namespace contains an Application with `name` matching `<application-name>`.
3. The Application contains a sensitive parameter in `deployParameters` linked via the `cred` macro to an existing
   Credential.
4. No other parameter references the same `cred-id` and credential field.
5. `CRED_ROTATION_PAYLOAD` contains one `rotation_items` entry for the Application-level `deployment` context:

   ```json
   {
     "rotation_items": [
       {
         "namespace": "<namespace-name>",
         "application": "<application-name>",
         "context": "deployment",
         "parameter_key": "db.connection.password",
         "parameter_value": "<new-value>"
       }
     ]
   }
   ```

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<json-in-string>`
- `CRED_ROTATION_FORCE`: `false`

**Expected Results:**

- The credential value linked to the target parameter is updated to `<new-value>`.
- The `credential_rotation` step completes with success status.

## TC-005-003: Update credentials from multiple rotation items

**Status:** New

**Description:**
Verify that one payload with several `rotation_items` from the `pipeline`, `deployment`, and `runtime` contexts
rotates every target credential when no target credential is linked to other parameters. Covers
[UC-CR-TPR-3](/docs/use-cases/credential-rotation.md#uc-cr-tpr-3-update-credentials-from-multiple-rotation_items).

> [!NOTE]
> The scenario named `UC-CR-TPR-3` in `cucumber_tests/features/credential-rotation.feature` checks a dry run with
> affected parameters, not this use case. The defect described in
> [TC-005-001](#tc-005-001-update-credential-from-pipeline-parameter) applies here too.

**Test Data:**

None. The case is not automated.

**Pre-requisites:**

1. The Environment Instance contains every Namespace and Application that the payload references.
2. `CRED_ROTATION_PAYLOAD` contains several `rotation_items` that use each of the contexts:

   - `pipeline`, which targets `e2eParameters`
   - `deployment`, which targets `deployParameters`
   - `runtime`, which targets `technicalConfigurationParameters`

3. Each payload item references an existing sensitive parameter linked via the `cred` macro.
4. No target credential is linked to other parameters.
5. No payload item with `context: pipeline` sets `application`.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<json-in-string-with-multiple-rotation-items>`
- `CRED_ROTATION_FORCE`: `false`

**Expected Results:**

- Every target credential value is updated to the value from its payload item.
- The `credential_rotation` step completes with success status.

## TC-005-004: Reject affected credential update

**Status:** Active

**Description:**
Verify that rotation fails without credential changes when other sensitive parameters share the target credential
and force mode is disabled. The affected parameters can be in the same Environment or in another Environment of the
same cluster. Covers
[UC-CR-LCH-1](/docs/use-cases/credential-rotation.md#uc-cr-lch-1-reject-affected-credential-update).

**Test Data:**

- cucumber_tests/test_data/e2e/uc_cr_common/configuration/config.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Credentials/credentials.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_4/configuration/config.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_4/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_4/environments/test-cluster/test-env/Credentials/credentials.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_4/environments/test-cluster/test-env-2/Namespaces/test-ns2/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_4/environments/test-cluster/test-env-2/Credentials/credentials.yml
- test_data/test_cred_rotation/payload.json
- test_data/test_cred_rotation/affected-sensitive-parameters.yaml

**Pre-requisites:**

1. The target sensitive parameter exists and is linked via the `cred` macro.
2. One or more other sensitive parameters reference the same `cred-id` and the same credential field (`username`,
   `password`, or `secret`).
3. The linked parameters are in one of these locations:

   - The same Environment Credentials file
   - One or more Shared Credentials files
   - Other Environment Instances within the target Environment's cluster

4. `CRED_ROTATION_PAYLOAD` contains a valid rotation request.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<json-in-string>`
- `CRED_ROTATION_FORCE`: `false`, or not set

**Expected Results:**

- The `credential_rotation` step fails.
- The job log contains `Credentials updates are skipped because CRED_ROTATION_FORCE is not enabled`.
- No credential file is changed.
- `affected-sensitive-parameters.yaml` is created at the Instance repository root and lists every detected affected
  parameter.

## TC-005-005: Update affected credentials in force mode

**Status:** Active

**Description:**
Verify that force mode rotates a credential shared by several sensitive parameters, in the Environment Credentials
file and in Shared Credentials files. Covers
[UC-CR-LCH-2](/docs/use-cases/credential-rotation.md#uc-cr-lch-2-update-affected-credentials-in-force-mode).

**Test Data:**

- cucumber_tests/test_data/e2e/uc_cr_common/configuration/config.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Credentials/credentials.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_3/configuration/config.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_3/environments/test-cluster/test-env/Inventory/env_definition.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_3/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_3/environments/test-cluster/credentials/shared-db-cred.yml
- test_data/test_cred_rotation/payload.json
- test_data/test_environments/cluster-02/credentials/sample-cloud-name-creds.yml

**Pre-requisites:**

1. The target sensitive parameter exists and is linked via the `cred` macro.
2. One or more other sensitive parameters reference the same `cred-id` and the same credential field.
3. The linked parameters span at least one of these locations:

   - The Environment Credentials file of the target Environment
   - A Shared Credentials file
   - The Environment Credentials file of another affected Environment

4. `CRED_ROTATION_PAYLOAD` contains a valid rotation request.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<json-in-string>`
- `CRED_ROTATION_FORCE`: `true`

**Expected Results:**

- The target credential field is updated to the new value in every credential file that contains the Credential.
- All linked sensitive parameters reference the rotated value through the shared Credential.
- The `credential_rotation` step completes with success status.
- `affected-sensitive-parameters.yaml` is created at the Instance repository root.

## TC-005-006: Rotate target when no affected parameters exist

**Status:** Active

**Description:**
Verify that force mode rotates the target credential and creates no report when no other parameter shares the
credential. Covers
[UC-CR-VAL-1](/docs/use-cases/credential-rotation.md#uc-cr-val-1-rotate-target-when-no-affected-parameters-exist).

> [!NOTE]
> The automated scenario is tagged `@xfail_cr_no_affected_rotation` because `run_cred_rotation()` fails with
> "No affected parameters found" instead of rotating the target. The scenario fails as unexpected pass once the
> defect is fixed.

**Test Data:**

- cucumber_tests/test_data/e2e/uc_cr_common/configuration/config.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Credentials/credentials.yml

**Pre-requisites:**

1. `CRED_ROTATION_PAYLOAD` contains one or more valid `rotation_items`.
2. Each payload item points to an existing sensitive parameter linked via the `cred` macro.
3. No payload item has other affected parameters within the target Environment's cluster.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<json-in-string>`
- `CRED_ROTATION_FORCE`: `true`

**Expected Results:**

- Every target credential value is updated to the new value.
- The `credential_rotation` step completes with success status.
- `affected-sensitive-parameters.yaml` is not created.

## TC-005-007: Plaintext payload with encryption enabled

**Status:** Active

**Description:**
Verify that a plaintext payload rotates credentials stored in SOPS-encrypted credential files, and that the updated
files stay encrypted. Covers
[UC-CR-ENC-1](/docs/use-cases/credential-rotation.md#uc-cr-enc-1-update-credentials-with-plaintext-payload-when-encryption-is-enabled).

**Test Data:**

- cucumber_tests/test_data/e2e/uc_cr_common_sops/configuration/config.yml
- cucumber_tests/test_data/e2e/uc_cr_common_sops/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_common_sops/environments/test-cluster/test-env/Credentials/credentials.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_3/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_lch_3/environments/test-cluster/credentials/shared-db-cred.yml

**Pre-requisites:**

1. `/configuration/config.yml` contains `crypt: true` and `crypt_backend: SOPS`.
2. The credential files are SOPS-encrypted with a key that EnvGene can decrypt.
3. The target sensitive parameter exists and is linked via the `cred` macro.
4. One or more other sensitive parameters reference the same `cred-id` and the same credential field.
5. `CRED_ROTATION_PAYLOAD` contains plaintext JSON in string form.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<plaintext-json-in-string>`
- `CRED_ROTATION_FORCE`: `true`

**Expected Results:**

- The plaintext payload is processed.
- Credential values are updated according to the payload.
- The updated credential files remain SOPS-encrypted in the repository.
- The `credential_rotation` step completes with success status.

## TC-005-008: Encrypted payload with encryption enabled

**Status:** New

**Description:**
Verify that an encrypted payload is decrypted and rotates credentials stored in SOPS-encrypted credential files,
and that the updated files stay encrypted. Covers
[UC-CR-ENC-2](/docs/use-cases/credential-rotation.md#uc-cr-enc-2-update-credentials-with-encrypted-payload-when-encryption-is-enabled).

**Test Data:**

None. The case is not automated.

**Pre-requisites:**

1. `/configuration/config.yml` contains `crypt: true` and `crypt_backend: SOPS`.
2. The target sensitive parameter exists and is linked via the `cred` macro.
3. One or more other sensitive parameters reference the same `cred-id` and the same credential field.
4. `CRED_ROTATION_PAYLOAD` is encrypted with a key that EnvGene can decrypt.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<encrypted-json-in-string>`
- `CRED_ROTATION_FORCE`: `true`

**Expected Results:**

- The encrypted payload is decrypted and processed.
- Credential values are updated according to the payload.
- The updated credential files remain SOPS-encrypted in the repository.
- The `credential_rotation` step completes with success status.

## TC-005-009: Plaintext payload with encryption disabled

**Status:** Active

**Description:**
Verify that a plaintext payload rotates credentials in plaintext credential files when encryption is disabled.
Covers
[UC-CR-ENC-3](/docs/use-cases/credential-rotation.md#uc-cr-enc-3-update-credentials-with-plaintext-payload-when-encryption-is-disabled).

**Test Data:**

- cucumber_tests/test_data/e2e/uc_cr_common/configuration/config.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Namespaces/test-ns/namespace.yml
- cucumber_tests/test_data/e2e/uc_cr_common/environments/test-cluster/test-env/Credentials/credentials.yml

**Pre-requisites:**

1. `/configuration/config.yml` contains `crypt: false`.
2. The target sensitive parameter exists and is linked via the `cred` macro.
3. One or more other sensitive parameters reference the same `cred-id` and the same credential field.
4. `CRED_ROTATION_PAYLOAD` contains plaintext JSON in string form.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<plaintext-json-in-string>`
- `CRED_ROTATION_FORCE`: `true`

**Expected Results:**

- The plaintext payload is processed.
- Credential values are updated according to the payload.
- The `credential_rotation` step completes with success status.

## TC-005-010: Encrypted payload with encryption disabled

**Status:** New

**Description:**
Verify that an encrypted payload is decrypted and rotates credentials in plaintext credential files when encryption
is disabled. Covers
[UC-CR-ENC-4](/docs/use-cases/credential-rotation.md#uc-cr-enc-4-update-credentials-with-encrypted-payload-when-encryption-is-disabled).

> [!NOTE]
> The scenario named `UC-CR-ENC-4` in `cucumber_tests/features/credential-rotation.feature` checks a plaintext
> payload against an encrypted Shared Credentials file, not this use case.

**Test Data:**

None. The case is not automated.

**Pre-requisites:**

1. `/configuration/config.yml` contains `crypt: false`.
2. The target sensitive parameter exists and is linked via the `cred` macro.
3. One or more other sensitive parameters reference the same `cred-id` and the same credential field.
4. `CRED_ROTATION_PAYLOAD` is encrypted with a key that EnvGene can decrypt.

**Steps:**

- `ENV_NAMES`: `<cluster-name>/<env-name>`
- `CRED_ROTATION_PAYLOAD`: `<encrypted-json-in-string>`
- `CRED_ROTATION_FORCE`: `true`

**Expected Results:**

- The encrypted payload is decrypted and processed.
- Credential values are updated according to the payload.
- The `credential_rotation` step completes with success status.
