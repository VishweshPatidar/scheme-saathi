/**
 * Splits an answer into pieces of normal and bold text, with the same rules as AnswerFormatter.java:
 * "* item" becomes "• item", and "**word**" becomes bold.
 * Example: 'Pay **Rs. 20**' -> [{ text: 'Pay ', bold: false }, { text: 'Rs. 20', bold: true }]
 */
export function formatAnswer(answer) {
  return answer
    .trim()
    .replace(/^[ \t]*[*-][ \t]+/gm, '• ')
    .split(/\*\*([^*\n]+?)\*\*/)
    .map((text, i) => ({ text, bold: i % 2 === 1 })) // split() puts every bold part at an odd position
    .filter(({ text }) => text);
}
