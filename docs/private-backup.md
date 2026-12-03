# Optional encrypted backup

Use one repository with two independent inputs:

- `data/public.ged`: reviewed public projection, used to build the website.
- `archive/tree.ged.age`: optional full encrypted snapshot. Never put the unencrypted input or the identity file in Git or CI.

Use [age](https://github.com/FiloSottile/age#readme) locally. On a Mac, install it with Homebrew. Keep the identity outside all Git checkouts and synced folders; make a protected offline backup.

```sh
brew install age
identity="$HOME/.config/family-tree/age/identity.txt"
(umask 077; mkdir -p "$(dirname "$identity")" && age-keygen -o "$identity")
age-keygen -y "$identity"  # outputs the shareable recipient, not the secret key
```

From the repository checkout, with the plaintext GEDCOM stored outside it:

```sh
full="/absolute/path/outside/the/repo/full-tree.ged"
mkdir -p archive
age -r "$(age-keygen -y "$identity")" -o archive/tree.ged.age "$full"
(set -o pipefail; age -d -i "$identity" archive/tree.ged.age | cmp - "$full")
```

Only after the comparison succeeds, stage the exact ciphertext path. Never use a broad add command for a private snapshot. Git tracks versions of the binary, not a readable diff. Public copies can outlive deletion: rotating a lost or compromised key cannot make old public copies private again. Publish ciphertext only if comfortable with that risk and the visible file sizes and update times. The CI does not decrypt the backup.
