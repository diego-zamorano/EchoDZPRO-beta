"""Conservative format preflight; a match is never a decoded acquisition."""
from dataclasses import dataclass
from enum import StrEnum
import math
import re
from .io import ByteSource, Limits, InvalidRecording, UnsupportedFormat, CancellationToken, report


class Format(StrEnum):
    RSD = 'Garmin RSD'
    AIR_BIN = 'Airborne radar BIN'
    GPR_TXT = 'GPR TXT'
    BUBBLES_TXT = 'Bubbles TXT'
    BUBBLES_DAT = 'Bubbles DAT'
    SEGY = 'SEG-Y'
    REFLEX = 'ReflexW'


@dataclass(frozen=True, slots=True)
class Candidate:
    format: Format
    evidence: str
    size: int
    needs_metadata: bool = False


def rsd(source, head):
    if b'\x7c\x4b\x26\xd9' not in head[:1024]:
        return None
    if source.size <= 20480:
        raise InvalidRecording('Truncated Garmin RSD header or missing records.')
    return Candidate(Format.RSD, 'Garmin magic in first 1024 bytes; records not checked', source.size)


def gpr_txt(source, head):
    from .gpr_txt import _HEADER
    if source.path.suffix.lower() == ".txt" and not head.lstrip().startswith(b"SAMPLERATE"):
        for match in re.finditer(rb"(?m)^TRAZA", head):
            if _HEADER.match(head, match.end(), match.end()+256):
                return Candidate(Format.GPR_TXT, "TRAZA instrument clock and GPS; confirm sample interval", source.size, True)


def bubbles_txt(source, head):
    m = re.match(rb'^[ \t]*SAMPLERATE[ \t]+([^\r\n]+)(?:\r?\n)', head)
    if not m:
        if head.lstrip().startswith(b'SAMPLERATE'):
            raise InvalidRecording('Invalid or incomplete Bubbles sample-rate header.')
        return None
    try:
        rate = float(m[1])
    except ValueError as exc:
        raise InvalidRecording('Invalid Bubbles sample rate.') from exc
    if not math.isfinite(rate) or rate <= 0 or source.size <= m.end():
        raise InvalidRecording('Invalid Bubbles sample rate or missing body.')
    return Candidate(Format.BUBBLES_TXT, 'SAMPLERATE header; traces not checked', source.size)


def bubbles_dat(source, head):
    if source.path.suffix.lower() != '.dat':
        return None
    from .seismic_extended import reflex_header
    if reflex_header(source.path) is not None:return None
    if len(head) < 158:
        raise InvalidRecording('Truncated Bubbles DAT header.')
    ns = int.from_bytes(head[4:8], 'little')
    expected = bytearray(158)
    expected[4:8] = head[4:8]
    expected[112:114] = b'\x80\x3f'
    expected[126] = 1
    if head[:158] != expected or not 2 <= ns <= 10_000_000:
        raise UnsupportedFormat('Unrecognized Bubbles DAT header.')
    if source.size < 158+4*ns or source.size % (158+4*ns):
        raise InvalidRecording('Incomplete Bubbles DAT record.')
    return Candidate(Format.BUBBLES_DAT, 'Known 158-byte DAT header; sampling/GPS metadata needed', source.size, True)


def reflex(source,head):
    ext=source.path.suffix.lower()
    if ext not in (".dat",".par") and not re.fullmatch(r"\.\d{2}[rt]",ext):return None
    from .seismic_extended import reflex_header,canonical,reflex_info
    p=canonical(source.path)
    if ext==".dat" and reflex_header(p) is None:return None
    info=reflex_info(p)
    return Candidate(Format.REFLEX,f"Paired ReflexW header: {info['ns']} samples, {info['nt']} traces",source.size,True)

def segy(source, head):
    if source.path.suffix.lower() not in ('.sgy', '.segy', '.seg'):
        return None
    if len(head) < 3600:
        raise InvalidRecording('Truncated SEG-Y headers.')
    from echodzpro.radar_segy import MARKER, layout
    if head.startswith(MARKER):
        layout(head, source.size)
        return Candidate(Format.SEGY, "EchoDZPRO radar SEG-Y Rev 2.1", source.size)
    from echodzpro.segy_export import MARKER_V2
    if head.startswith(MARKER_V2):
        import struct
        b=head[3200:3600]
        rev, fixed=struct.unpack_from('>HH',b,300)
        extra=struct.unpack_from('>H',b,306)[0]
        blocks=struct.unpack_from('>h',b,304)[0]
        ns=struct.unpack_from('>I',b,68)[0]
        dt=struct.unpack_from('>d',b,72)[0]
        legacy_ns=struct.unpack_from('>H',b,20)[0]
        code=struct.unpack_from('>H',b,24)[0]
        start=3600+3200*blocks
        stride=240+4*ns
        if (rev!=0x0201 or fixed!=1 or extra!=0 or blocks<0 or
                b[96:100]!=b'\x01\x02\x03\x04' or code!=5 or not 2<=ns<=65535
                or legacy_ns!=ns or not math.isfinite(dt) or dt<=0
                or source.size<start+stride or (source.size-start)%stride):
            raise UnsupportedFormat('Unsupported or inconsistent EchoDZPRO seismic SEG-Y Rev 2.1.')
        return Candidate(Format.SEGY,'big-endian EchoDZPRO seismic SEG-Y Rev 2.1',source.size)
    txt, b = head[:3200], head[3200:3600]
    # Text may be ASCII or EBCDIC. Recognize explicit exclusions only.
    for encoding in ('ascii', 'cp500'):
        t = txt.decode(encoding, errors='replace').upper()
        if re.search(r'\b(?:GPR|GROUND[ -]PENETRATING RADAR|AIRBORNE RADAR|RADARGRAM)\b', t):
            raise UnsupportedFormat('Radar is outside the supported scope.')
    layouts = []
    for endian in ('big', 'little'):
        def u(i, signed=False): return int.from_bytes(b[i:i+2], endian, signed=signed)
        dt, ns, code, rev, ext = u(16), u(20), u(24), u(300), u(304, True)
        if not dt or ns < 2 or code not in (1,2,3,5) or rev not in (0,256) or ext < 0:
            continue
        start, stride = 3600+3200*ext, 240+ns*(2 if code == 3 else 4)
        if source.size >= start+stride and (source.size-start) % stride == 0:
            layouts.append(endian)
    if len(layouts) != 1:
        raise UnsupportedFormat('Unsupported, truncated or ambiguous SEG-Y layout.')
    known = txt.startswith(b'C01 SONARDZPRO SEG-Y REV 1 | SEISMIC SECTION')
    return Candidate(Format.SEGY, f'{layouts[0]}-endian candidate; trace headers and scientific domain not validated', source.size, not known)


class FormatRegistry:
    def __init__(self):
        self._probes = []

    def register(self, probe):
        if not callable(probe) or probe in self._probes:
            raise ValueError('Provide a unique callable probe.')
        self._probes.append(probe)

    def detect(self, source, *, token=None):
        token = token or CancellationToken()
        if source.path.suffix.lower() in ('.gpr', '.rd3', '.rd7', '.dzt', '.dt1', '.rad', '.rd5'):
            raise UnsupportedFormat('Radar is outside the supported scope.')
        # 3600 bytes are necessary for SEG-Y preflight; fail explicitly if budget smaller.
        from .airborne import channel,campaign
        if channel(source.path):
            token.check()
            if source.size%4 or (campaign(source.path) and source.size%(4*8192)):
                raise InvalidRecording("Incomplete airborne radar BIN.")
            return Candidate(Format.AIR_BIN, "AD channel suffix. Verify Float32 trace geometry.", source.size, not campaign(source.path))
        head = source.read(0, min(source.size, 3600), token=token)
        results = []
        errors = []
        for probe in self._probes:
            token.check()
            try:
                result = probe(source, head)
            except (InvalidRecording, UnsupportedFormat) as exc:
                errors.append(exc)
            else:
                if result is not None:
                    results.append(result)
        token.check()
        if len(results) > 1 or (results and errors):
            raise UnsupportedFormat('Conflicting format evidence.')
        if errors:
            raise errors[0]
        if not results:
            raise UnsupportedFormat('Unrecognized or unsupported acoustic format.')
        result = results[0]
        expected = {'.rsd':Format.RSD, '.sgy':Format.SEGY, '.segy':Format.SEGY, '.seg':Format.SEGY, '.txt':Format.GPR_TXT if result.format == Format.GPR_TXT else Format.BUBBLES_TXT}.get(source.path.suffix.lower())
        if (expected is not None and expected != result.format) or source.path.suffix.lower() in ('.bin','.csv'):
            raise UnsupportedFormat('File extension conflicts with acoustic format evidence.')
        return result


def default_registry():
    registry = FormatRegistry()
    for probe in (rsd, gpr_txt, bubbles_txt, bubbles_dat, segy, reflex):
        registry.register(probe)
    return registry


@dataclass(frozen=True, slots=True)
class PreflightResult:
    path: str
    candidate: Candidate | None
    error: str | None


def preflight_many(paths, *, registry=None, limits=Limits(), token=None, progress=None):
    """Return a summary only after the whole batch; no project state is changed."""
    from .io import ReaderError, Cancelled
    registry = registry if registry is not None else default_registry()
    token = token or CancellationToken()
    paths = tuple(paths)
    results = []
    report(token, progress, 0, len(paths))
    for i, path in enumerate(paths, 1):
        token.check()
        try:
            candidate = registry.detect(ByteSource(path, limits), token=token)
        except Cancelled:
            raise
        except (ReaderError, OSError) as exc:
            results.append(PreflightResult(str(path), None, str(exc)))
        else:
            results.append(PreflightResult(str(path), candidate, None))
        report(token, progress, i, len(paths))
    return tuple(results)
