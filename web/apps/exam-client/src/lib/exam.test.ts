import { describe, expect, it } from "vitest";
import { evaluate } from "../features/exam/Calculator";
import { arrange, type Paper } from "./paper";
import { isAnswered, merge, pending } from "./responses";

describe("calculator", () => {
  it("follows operator precedence without eval", () => {
    expect(evaluate("2+3×4")).toBe(14);
    expect(evaluate("(2+3)×4")).toBe(20);
    expect(evaluate("−5+2")).toBe(-3);
    expect(evaluate("7÷2")).toBe(3.5);
    expect(evaluate("0.1+0.2")).toBe(0.3);
  });
  it("rejects incomplete input", () => {
    expect(() => evaluate("2+")).toThrow();
    expect(() => evaluate("1÷0")).toThrow();
  });
});

describe("answer queue", () => {
  const local = { q1: { answer: { selected: ["B"] }, flagged: false, revision: 5, time_spent_sec: 20, dirty: true } };
  it("keeps the newer local answer over an older server copy", () => {
    const m = merge(local, [{ paper_item_id: "q1", revision: 3, answer: { selected: ["A"] }, flagged: false }]);
    expect(m.q1!.answer).toEqual({ selected: ["B"] });
    expect(pending(m)).toHaveLength(1);
  });
  it("takes the server copy when it is as new or newer", () => {
    const m = merge(local, [{ paper_item_id: "q1", revision: 5, answer: { selected: ["C"] }, flagged: true }]);
    expect(m.q1).toMatchObject({ answer: { selected: ["C"] }, dirty: false, time_spent_sec: 20 });
    expect(pending(m)).toHaveLength(0);
  });
  it("knows when a question is answered", () => {
    expect(isAnswered(null)).toBe(false);
    expect(isAnswered({ html: "<p><br></p>" })).toBe(false);
    expect(isAnswered({ html: "<p>Ohm</p>" })).toBe(true);
    expect(isAnswered({ blanks: ["", ""] })).toBe(false);
    expect(isAnswered({ pairs: { a: "b" } })).toBe(true);
    expect(isAnswered({ value: "0", unit: null })).toBe(true);
  });
});

describe("arrange", () => {
  const opt = (label: string, position: number) => ({ label, body_html: label, position });
  const paper = { items: [
    { id: "a", position: 1, options: [opt("A", 1), opt("B", 2)] },
    { id: "b", position: 2, options: [] },
  ] } as unknown as Paper;
  it("applies the candidate's question and option order", () => {
    const out = arrange(paper, ["b", "a"], { a: ["B", "A"] });
    expect(out.map((i) => i.id)).toEqual(["b", "a"]);
    expect(out[1]!.options.map((o) => o.label)).toEqual(["B", "A"]);
  });
  it("never drops a question missing from the order", () => {
    expect(arrange(paper, ["b"], null).map((i) => i.id)).toEqual(["b", "a"]);
  });
});
