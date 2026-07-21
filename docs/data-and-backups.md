# Data and backups

PromptVault keeps all user-created content in the local `promptvault/data/` directory. This directory is created the first time the application starts and is intentionally ignored by Git.

## Portable library export

Use **Export** in the PromptVault header to download the complete library as one ZIP file. Before the download starts, PromptVault reports the total prompts and categories being exported. The archive contains a versioned JSON manifest plus every stored sample image. It includes prompt text, timestamps, category names, colours and ordering, and all prompt-to-category assignments.

Use **Import** to merge one of these archives into the current vault. Category names are matched after trimming and without regard to case; prompt text is matched exactly after trimming. Existing records and images are not overwritten. Missing assignments and images are added, so importing the same archive again does not create duplicates.

PromptVault retains import support for previously published export versions. The archive contract and its evolution rules are documented in [Export format](export-format.md).

The portable export is suitable for backup and transfer. A filesystem backup remains useful when you need an exact copy of the underlying SQLite database and image directory.

## What to back up

Back up the entire data directory as one unit:

```text
promptvault/data/
|-- promptvault.db
`-- images/
```

The SQLite database contains prompt text, categories, image filenames, and timestamps. The `images` directory contains the uploaded files. A useful backup needs both.

## Create a consistent backup

1. Stop PromptVault so that no write is in progress.
2. Copy the complete `promptvault/data/` directory to a dated backup location.
3. Start PromptVault again.

Stopping the application first ensures that the database and image directory represent the same point in time. Avoid copying only `promptvault.db`, because the restored records could then refer to missing images.

## Restore or move a vault

1. Stop PromptVault.
2. If the target installation already has data, move its `promptvault/data/` directory aside rather than overwriting it immediately.
3. Copy the backed-up `data` directory into `promptvault/`.
4. Start PromptVault and check several prompts and images.
5. Keep the previous directory until the restored vault has been verified.

The application runs forward-compatible startup migrations when needed. Keep an untouched copy of an older vault until you have confirmed that it opens correctly with a newer version of PromptVault.

## Deletion and recovery

- Deleting a prompt removes its database record and its attached image file.
- Replacing an image removes the previous image file.
- Deleting a category removes its assignments but leaves the prompts and images intact.
- PromptVault does not currently provide undo, history, or a recycle bin.

Regular backups are therefore the recovery mechanism for accidental prompt or image deletion.

## Privacy and exposure

PromptVault does not send vault contents to a cloud service. It also has no authentication or access control, so run it on `127.0.0.1` and do not expose the server directly to an untrusted network.
