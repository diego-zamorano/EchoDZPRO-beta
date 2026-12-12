"""Reader infrastructure; real acquisition decoders arrive in later milestones."""
from .io import (ByteSource, FlatArraySource, Limits, CancellationToken, ReaderError,
                 InvalidRecording, UnsupportedFormat, SourceChanged, BudgetExceeded, Cancelled)
from .formats import Format, Candidate, FormatRegistry, default_registry, preflight_many
from .cache import SourceCache, CacheBusy, CacheCorrupt

from .rsd import index_rsd, RSDIndex, RSDStructureError, ChannelSummary

from .rsd_decode import RSDRecording, Pulse, PingMetadata, Header, Transducer, match_times

from .bubbles_txt import BubblesTXT, read_bubbles_txt
