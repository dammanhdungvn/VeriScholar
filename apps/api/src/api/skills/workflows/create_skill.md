---
name: create_skill
command: /create-skill
description: Author or customize project-local skills inside {workspace_dir}/.agents/skills/<slug>/SKILL.md.
category: workflow
always_on: false
---

# Project-Local Custom Skill Creation

This workflow guides the creation of project-specific custom skills within the draft workspace, allowing authors to define tailored conventions, journal checklists, and domain-specific rules.

## 1. Skill Location and Hierarchy
Custom skills are located inside the draft workspace:
- File path: `.agents/skills/<skill_slug>/SKILL.md` (or `.agents/skills/<skill_slug>.md`)
- Precedence: When a workspace skill shares a name or slug with a built-in skill, the workspace skill automatically overrides the built-in version for that draft.
- Security: All skill files must strictly reside within the draft workspace root; out-of-workspace symlinks are safely ignored.

## 2. Frontmatter Specification
Every custom skill must begin with standard YAML frontmatter:
```yaml
---
name: ieee_guidelines
command: /ieee-guidelines
description: Venue-specific typography and section budgeting for IEEE Transactions.
category: workspace
always_on: false
---
```

### Frontmatter Fields:
- `name`: Clean alphanumeric identifier with underscores (e.g., `ieee_guidelines`).
- `command`: Slash command invoking the skill (e.g., `/ieee-guidelines`).
- `description`: A single, informative summary sentence explaining the skill's purpose.
- `category`: Category name (`workspace`, `workflow`, `typography`, etc.).
- `always_on`: Boolean (`false` for on-demand workflow skills, `true` for baseline rules injected in every prompt).

## 3. Skill Content Architecture
Structure custom skills with:
1. **Scope and Preconditions:** When this guidance applies.
2. **Specific Rules and Prohibitions:** Concrete LaTeX do's and don'ts.
3. **Reference Snippets:** Validated LaTeX templates, macros, and environments.
4. **Verification Criteria:** How to verify that generated or modified code complies.
