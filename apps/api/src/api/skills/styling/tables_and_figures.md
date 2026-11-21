---
name: tables_and_figures
command: /tables
description: Professional booktabs rules, column alignment, captions, and figure placement.
category: styling
always_on: true
---

# Academic Tables and Figures Styling Guidelines

This skill defines presentation standards for scientific tables, charts, and diagrams conforming to IEEE, ACM, Springer, and ACL formatting standards.

## 1. Professional Booktabs Rules
- **NEVER Use Vertical Lines:** Never use vertical rules (`|`) in any academic table. Tables are read horizontally, not vertically.
- **Use `booktabs` Delimiters:**
  - `\toprule`: Heavy rule at the top of the table header.
  - `\midrule`: Thin rule separating column headers from data, or dividing summary rows.
  - `\bottomrule`: Heavy rule at the base of the table before notes or caption.
  - `\cmidrule(lr){i-j}`: Sub-rules for spanning column headers with trimming `(lr)`.
- **Row Spacing:** Use `\addlinespace` or `\renewcommand{\arraystretch}{1.15}` to add subtle vertical breathing room between logical groups of rows. Never insert raw `\vspace` inside tabular rows.

## 2. Column Alignment and Formatting
- **Text vs. Numbers:**
  - Left-align (`l`) categorical descriptions, model names, and text columns.
  - Right-align (`r`) or center (`c`) numeric values, percentages, and metrics.
  - Align decimal points using the `siunitx` package with `S` column format (e.g., `S[table-format=2.2]`).
- **Best Results Highlighting:**
  - Use `\textbf{}` for the best result in a column or category.
  - Use `\underline{}` for the second-best result.
  - Clearly state in table notes: *"Bold indicates best performance; underline indicates second-best."*
- **Table Width:** Prefer `\begin{table}[t]` with standard `tabular`. If fitting column width, use `tabularx` with `X` columns or `resizebox{\linewidth}{!}{...}` judiciously without distorting font sizes.

## 3. Captions and Label Placements
- **Tables:** Captions MUST go **ABOVE** the table:
  ```latex
  \begin{table}[t]
    \centering
    \caption{Performance comparison on benchmark datasets.}
    \label{tab:main_results}
    \begin{tabular}{l ccc}
      \toprule
      Model & BLEU $\uparrow$ & ROUGE-1 $\uparrow$ & Latency (ms) $\downarrow$ \\
      \midrule
      Baseline & 28.4 & 41.2 & 142 \\
      Ours & \textbf{32.1} & \textbf{45.8} & \textbf{98} \\
      \bottomrule
    \end{tabular}
  \end{table}
  ```
- **Figures:** Captions MUST go **BELOW** the figure:
  ```latex
  \begin{figure}[t]
    \centering
    \includegraphics[width=0.9\linewidth]{figures/architecture.pdf}
    \caption{High-level architectural overview of the neural co-author pipeline.}
    \label{fig:arch_overview}
  \end{figure}
  ```
- **Self-Contained Captions:** Captions must be descriptive enough for readers to understand the figure or table without consulting the main body text.

## 4. Subfigures and Multi-Panel Visualizations
- Use the modern `subcaption` package (`\begin{subfigure}[b]{0.48\textwidth}`) rather than deprecated `subfig` or `subtable`.
- Label panels systematically with `(a)`, `(b)`, `(c)`, and refer to them as `Figure~\ref{fig:main}(a)`.
- Ensure vector formats (`.pdf`, `.svg`) are preferred over raster formats (`.png`, `.jpg`) for diagrams and charts.
