# Product Brief

Vault is a team password manager for small tech startups that are outgrowing the chaos of sharing credentials over Slack and Notion. It gives a team a single encrypted place to store, organize, and access shared credentials — with no backend, no account, and no setup beyond opening a browser. The vault is locked behind a master password, every credential is encrypted with AES-256-GCM, and nothing ever leaves the device. Version 2 would introduce a backend with real-time sync so credentials are available across the whole team's devices, role-based access so developers only see what they need, and an audit log so the team always knows who accessed what and when.

---

# What I'd Add Next

With three more days, I'd focus on what makes this a real product rather than a prototype. First, a lightweight backend — likely Supabase — to sync the encrypted vault across team members without ever exposing plaintext on the server. The encryption model stays the same; only the storage layer changes. Second, role-based access: not everyone on the team should see every credential — a developer shouldn't see the company card details, and a contractor shouldn't see internal admin accounts. Third, an audit log: every credential access, edit, and export gets timestamped and attributed to a user. This is non-negotiable the moment a team member leaves the company and you need to know what they touched. Finally, a browser extension for autofill — because a password manager that requires copy-paste loses to muscle memory every time, and autofill is the moment the tool earns its place in the daily workflow.
