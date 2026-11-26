// See COPYRIGHT.md for copyright information

import $ from "jquery";
import { IXNode } from "./ixnode.js";

describe("IXNode.htmlHidden", () => {
    afterEach(() => {
        document.body.innerHTML = "";
    });

    // jsdom has no checkVisibility(), so give the element one that reports
    // the given answer.
    function wrapper(rendered, className = "") {
        const e = document.createElement("span");
        e.className = className;
        e.textContent = "1,000";
        if (rendered !== undefined) {
            e.checkVisibility = () => rendered;
        }
        document.body.appendChild(e);
        return e;
    }

    function ixNode(...wrappers) {
        return new IXNode("f1", $(wrappers), 0);
    }

    test("is not hidden when checkVisibility() reports every wrapper rendered", () => {
        // jsdom has no layout, so jQuery's :hidden would report this hidden.
        expect(ixNode(wrapper(true), wrapper(true)).htmlHidden()).toBe(false);
    });

    test("is hidden when checkVisibility() reports a wrapper not rendered", () => {
        expect(ixNode(wrapper(true), wrapper(false)).htmlHidden()).toBe(true);
    });

    test("is not hidden when checkVisibility() reports not rendered but jQuery's :visible disagrees", () => {
        // As inside content-visibility: hidden, where the element still has
        // a layout box once something asks for one.
        const e = wrapper(false);
        Object.defineProperty(e, "offsetWidth", { value: 10 });
        expect(ixNode(e).htmlHidden()).toBe(false);
    });

    test("ignores wrappers marked ixbrl-no-highlight", () => {
        expect(ixNode(wrapper(true), wrapper(false, "ixbrl-no-highlight")).htmlHidden()).toBe(false);
    });

    test("is hidden when a rendered wrapper's text is transparent", () => {
        const e = wrapper(true);
        e.style.color = "transparent";
        expect(ixNode(e).htmlHidden()).toBe(true);
    });

    test("falls back to jQuery's :hidden without checkVisibility()", () => {
        const e = wrapper(undefined);
        expect(ixNode(e).htmlHidden()).toBe($(e).is(":hidden"));
    });
});
