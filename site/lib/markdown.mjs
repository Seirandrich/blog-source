import katex from 'katex';

// Sätteri parses dollar delimiters; KaTeX runs only while building the site.
function math(node, context, displayMode) {
  try {
    const value = katex.renderToString(node.value, {
      displayMode, throwOnError: true, trust: false, output: 'htmlAndMathml',
    });
    context.replaceNode(node, { type: 'html', value });
  } catch (error) {
    throw new Error(`${context.fileURL ?? 'Markdown'}:${node.position?.start.line ?? '?'}: ${error.message}`);
  }
}

export const mathPlugin = {
  name: 'blog-math',
  math(node, context) { math(node, context, true); },
  inlineMath(node, context) { math(node, context, false); },
};
