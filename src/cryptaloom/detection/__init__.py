"""Static detection: rule matching over parsed Python and C/C++ sources.

The module separates three concerns so each can be tested alone:

* a **detector** turns source text into ``Hit`` records. It knows one language's
  syntax and nothing about persistence, confidence or reporting;
* the **engine** owns policy: which files to read, how a hit becomes a
  :class:`~cryptaloom.core.models.Finding`, and when a result must be
  downgraded to a candidate;
* the **report** carries counters the UI and CLI display verbatim.

The detectors resolve import aliases and a narrow set of same-scope key-factory
bindings; they do not follow wrappers, class fields or returned keys. A finding
means "this call expression appears here", never "this cryptography runs at
this point".
"""

from cryptaloom.detection.engine import DetectionEngine
from cryptaloom.detection.models import DetectionReport, FileResult, Hit

__all__ = ["DetectionEngine", "DetectionReport", "FileResult", "Hit"]
