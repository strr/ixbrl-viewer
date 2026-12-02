// See COPYRIGHT.md for copyright information

import $ from 'jquery'
import { iXBRLViewer } from "./ixbrlviewer.js";
import { viewerConfigUrl } from "./util.js";

const scriptSrc = document.currentScript.src;

$(() => {
    const options = {
        showValidationWarningOnStart: true,
    };
    const configUrl = viewerConfigUrl(scriptSrc);
    if (configUrl !== null) {
        options["configUrl"] = configUrl;
    }

    const iv = new iXBRLViewer(options);
    iv.load();
});
