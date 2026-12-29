# Credential Encryption

This guide shows you how to protect sensitive credentials in your instance repository by encrypting them before committing to Git.

## Table of Contents

- [Credential Encryption](#credential-encryption)
  - [Table of Contents](#table-of-contents)
  - [How to enable Credential encryption](#how-to-enable-credential-encryption)
    - [Step 1: Install Required Tools](#step-1-install-required-tools)
    - [Step 2: Generate Encryption Keys](#step-2-generate-encryption-keys)
    - [Step 3: Configure Your Project](#step-3-configure-your-project)
    - [Step 4: Install Encryption Tools](#step-4-install-encryption-tools)
    - [Step 5: Make a Commit](#step-5-make-a-commit)
    - [Step 6: Verify Your Encryption is Working](#step-6-verify-your-encryption-is-working)
    - [Let Argo CD decrypt the Effective Set](#let-argo-cd-decrypt-the-effective-set)
    - [Troubleshooting Common Issues](#troubleshooting-common-issues)
  - [How to Migrate from Fernet to SOPS](#how-to-migrate-from-fernet-to-sops)
    - [Step 1: Prepare for Migration](#step-1-prepare-for-migration)
    - [Step 2: Set Up SOPS](#step-2-set-up-sops)
    - [Step 3: Update Configuration](#step-3-update-configuration)
    - [Step 4: Re-encrypt Files](#step-4-re-encrypt-files)
    - [Step 5: Update CI/CD Variables](#step-5-update-cicd-variables)
    - [Step 6: Test Migration](#step-6-test-migration)

## How to enable Credential encryption

Use this guide when you need to enable [Credential](/docs/envgene-objects.md#credential) encryption with SOPS in Instance repository

### Step 1: Install Required Tools

1. **Install SOPS CLI**:

   ```bash
   curl -Lo sops https://github.com/getsops/sops/releases/download/v3.8.1/sops-v3.8.1.linux.amd64
   chmod +x sops
   sudo mv sops /usr/local/bin/
   sops --version
   ```

2. **Install age encryption tool**:

   ```bash
   curl -Lo age.tar.gz https://github.com/FiloSottile/age/releases/latest/download/age-v1.1.1-linux-amd64.tar.gz
   tar -xzf age.tar.gz
   sudo mv age/age /usr/local/bin/
   sudo mv age/age-keygen /usr/local/bin/
   ```

### Step 2: Generate Encryption Keys

1. **Create your key pair**:

   ```bash
   age-keygen -o private-age-key.txt
   ```

   You'll see output like:

   ```text
   Public key: key-placeholder-123
   ```

2. **Extract the public key**:

   ```bash
   age-keygen -y private-age-key.txt > age_public_key.txt
   ```

3. **Store keys securely**:

   - Add [`PUBLIC_AGE_KEYS`](/docs/envgene-repository-variables.md#public_age_keys) to your CI/CD variables (content of age_public_key.txt)
   - Add [`ENVGENE_AGE_PRIVATE_KEY`](/docs/envgene-repository-variables.md#envgene_age_private_key) to your CI/CD variables (content of private-age-key.txt)
   - Mark both as protected/masked

### Step 3: Configure Your Project

1. **Enable SOPS encryption** in `/configuration/config.yml`:

   ```yaml
   crypt: true
   crypt_backend: SOPS
   ```

2. **Place key files locally**:

   - Copy `private-age-key.txt` to `.git/` directory
   - Copy `age_public_key.txt` to `.git/` directory
   - These files are ignored by Git and stay on your machine only

### Step 4: Install Encryption Tools

1. **Set up the pre-commit hook**:

   ```bash
   cp git_hooks/pre-commit .git/hooks/pre-commit
   chmod +x .git/hooks/pre-commit
   ```

2. **Install Python dependencies**:

   **Windows:**

   ```bash
   python -m venv .git_hook_venv
   .git_hook_venv\Scripts\activate
   pip install cryptography ruyaml ruamel.yaml jschon jschon-sort jsonschema click
   deactivate
   ```

   **Linux/macOS:**

   ```bash
   python -m venv .git_hook_venv
   source .git_hook_venv/bin/activate
   pip install cryptography ruyaml ruamel.yaml jschon jschon-sort jsonschema click
   deactivate
   ```

### Step 5: Make a Commit

- Run `git add` and `git commit`.
- Before the commit completes, the pre-commit hook encrypts the credential files with SOPS.

> [!IMPORTANT]
> The commit encrypts every credential file in the working tree, across all environments checked out locally,
> regardless of which file you edited.

### Step 6: Verify Your Encryption is Working

Confirm the commit encrypted the whole working tree:

- Confirm no credential file was left in plaintext. This command prints nothing when every file is covered:

  ```bash
  find . -path ./.git -prune -o -type f \( -name '*.yml' -o -name '*.yaml' \) -print \
    | grep -E '/[Cc]redentials/|(credentials|creds|custom-params)(\.|-)' \
    | while read -r f; do grep -q '^sops:' "$f" || echo "PLAINTEXT: $f"; done
  ```

### Let Argo CD decrypt the Effective Set

Configure EnvGene to encrypt the Effective Set for Argo CD's own key, so Argo CD can decrypt it without the
EnvGene private key. For how this works and why EnvGene uses a separate key pair, see
[Letting Argo CD decrypt the Effective Set](/docs/features/credential-encryption.md#letting-argo-cd-decrypt-the-effective-set).

1. Obtain the public key of the Argo CD key pair. Argo CD owns this pair; its private half,
   `DCL_CONFIG_SOPS_DCL2ARGO_AGE_PRIVATE_KEY`, stays on the Argo CD side and is never added to the instance
   repository.
2. Set the public key per Cloud in the `e2eParameters` of `cloud.yml` as
   [`DCL_CONFIG_SOPS_DCL2ARGO_AGE_PUBLIC_KEY`](/docs/e2e-parameters.md#dcl_config_sops_dcl2argo_age_public_key):

   ```yaml
   e2eParameters:
     DCL_CONFIG_SOPS_DCL2ARGO_AGE_PUBLIC_KEY: "age1abc123..."
   ```

3. Leave `PUBLIC_AGE_KEYS` and `ENVGENE_AGE_PRIVATE_KEY` unchanged.
4. Run the instance pipeline.

Confirm the result: `effective-set/pipeline/parameters.yaml` contains `DCL_CONFIG_SOPS_DCL2ARGO_AGE_PUBLIC_KEY`,
and the `credentials.yaml` files of the Effective Set carry a `sops:` block. The encrypted credential files of the
environment gain this recipient. EnvGene does not add it to a credential file of another environment, of a cluster
or of the repository. If the key is absent, confirm you set it in the Cloud's `e2eParameters`.

### Troubleshooting Common Issues

**Files not getting encrypted:**

- Check that `crypt` is not set to `false` in `/configuration/config.yml` (it defaults to `true`)
- Verify the pre-commit hook is executable
- Ensure your encryption keys are in the correct location

**CI/CD pipeline fails:**

- Confirm your encryption keys are properly set as CI/CD variables
- Check that variable names match exactly (`PUBLIC_AGE_KEYS` and `ENVGENE_AGE_PRIVATE_KEY`)
- Verify variables are marked as protected/masked

**Local development issues:**

- Ensure your local key files are in the `.git/` directory
- Check that Python dependencies are installed in the virtual environment
- Verify file permissions on the pre-commit hook

## How to Migrate from Fernet to SOPS

EnvGene no longer supports Fernet as a repository backend. A repository with Fernet-encrypted credential files
must move to SOPS before it runs a current EnvGene version. Step 1 decrypts the files with the pre-commit hook
of the EnvGene version that the repository uses now, because a current version cannot decrypt them.

### Step 1: Prepare for Migration

1. **Backup your current setup**:
   - Create a backup branch: `git checkout -b backup-fernet-encryption`
   - Commit current state: `git commit -m "Backup before SOPS migration"`

2. **Decrypt all Fernet-encrypted files**:
   First, ensure you have the Fernet secret key available:

   ```bash
   # Make sure the secret key is in the .git directory
   # The key should be in .git/secret_key.txt
   ```

   Then decrypt each credentials file using the internal script:

   ```bash
   # Set environment variables
   export ENV_NAME=<your_env_name>
   export SECRET_KEY=$(cat .git/secret_key.txt)

   # Decrypt each credentials file
   python3 git_hooks/crypt.py decrypt_cred_file -f <path-to-cred-file> -s $SECRET_KEY

   # Example for multiple files:
   python3 git_hooks/crypt.py decrypt_cred_file -f environments/<cloud-name>/<env-name>/Inventory/credentials/dev-creds.yaml -s $SECRET_KEY
   python3 git_hooks/crypt.py decrypt_cred_file -f environments/<cloud-name>/<env-name>/Inventory/credentials/staging-creds.yaml -s $SECRET_KEY
   python3 git_hooks/crypt.py decrypt_cred_file -f environments/<cloud-name>/<env-name>/Inventory/credentials/prod-creds.yaml -s $SECRET_KEY
   ```

   **Windows users:**

   ```cmd
   # Set environment variables
   set ENV_NAME=<your_env_name>
   set /p SECRET_KEY=<.git\secret_key.txt

   # Decrypt each credentials file
   python git_hooks\crypt.py decrypt_cred_file -f <path-to-cred-file> -s %SECRET_KEY%
   ```

   Verify all credential files are now in readable format (plain text, not encrypted).

### Step 2: Set Up SOPS

1. **Follow the SOPS setup steps** described in the [How to enable Credential encryption](#how-to-enable-credential-encryption) section above
2. **Generate age keys** and store them in CI/CD variables
3. **Install SOPS tools** and dependencies

### Step 3: Update Configuration

1. **Change encryption backend** in `/configuration/config.yml`:

   ```yaml
   crypt: true  # Re-enable encryption
   crypt_backend: SOPS  # Changed from Fernet
   ```

2. **Remove Fernet key file**:

   ```bash
   rm .git/secret_key.txt
   ```

3. **Add SOPS age keys**:

   - Place `private-age-key.txt` in `.git/` directory
   - Place `age_public_key.txt` in `.git/` directory

### Step 4: Re-encrypt Files

1. **Test the new setup** with a single file first:

   ```bash
   git add environments/<cloud-name>/<env-name>/Inventory/credentials//test.yml
   git commit -m "Test SOPS encryption"
   ```

2. **Verify SOPS encryption worked**:

   - Check that the committed file contains SOPS-encrypted content
   - Look for `sops:` metadata in the encrypted file

3. **Re-encrypt all credential files**:

   ```bash
   git add environments/<cloud-name>/<env-name>/Inventory/credentials/
   git commit -m "Migrate all credentials to SOPS encryption"
   ```

### Step 5: Update CI/CD Variables

1. **Remove old Fernet variables**:
   - Delete `SECRET_KEY` from CI/CD variables

2. **Verify SOPS variables are set**:
   - Confirm `PUBLIC_AGE_KEYS` is set
   - Confirm `ENVGENE_AGE_PRIVATE_KEY` is set
   - Both should be marked as protected/masked

### Step 6: Test Migration

1. **Push changes** and trigger CI/CD pipeline
2. **Verify pipeline works** with SOPS decryption
3. **Test in all environments** (dev, staging, prod)
4. **Delete backup branch** once migration is confirmed successful:

   ```bash
   git branch -d backup-fernet-encryption
   ```
