"""English explanations tied to processing operation keys and form labels."""
from .filter_examples import Op, QC
from .gains import HORIZONTAL
from . import radar_filters as radar

GUIDE = {}
GUIDE[Op.TIMED_ENERGY] = ('Energy gain follows the recorded time axis, with factor one before zero. '
                          'The axis reference is not necessarily a field-calibrated time zero.')
GUIDE[Op.TIMED_FUNCTION] = ('Power gain follows the recorded time axis, with factor one before zero. '
                            'The axis reference is not necessarily a field-calibrated time zero.')

GUIDE[Op.SEG_RUNNING] = ("Average neighboring traces within each navigation segment, preserving missing samples. "
    "The maximum GPS gap prevents averaging across separated tracks; inspect the resulting boundaries.")
GUIDE[Op.SEG_SUBTRACT] = ("Subtract the neighboring trace average within each navigation segment. "
    "The maximum GPS gap prevents crossing separated tracks, and missing GPS remains blank.")
GUIDE[Op.SEG_DIFFERENCE] = ("Subtract the previous trace within each navigation segment. "
    "The first supported trace of each segment is zero; missing GPS or a missing preceding sample "
    "remains blank. Inspect segment boundaries and navigation before interpretation.")


def describe(names,text):
    for name in names.split():
        GUIDE[Op[name]]=text


describe("DC RADAR_DC","Subtract the mean of each valid trace segment. Use this for a constant baseline shift. Slow drift may remain. Compare the zero-frequency peak before and after.")
describe("DEWOW RADAR_DEWOW","Subtract a moving average to remove slow baseline drift. Short windows follow faster variations and can remove broad reflections. Keep the window longer than the pulse you want to retain.")
describe("FFT_BP RADAR_BAND","Keep a frequency band. Locate useful reflections in the spectrum, place the lower edge above drift and the upper edge below high-frequency noise. Check for ripples around the isolated spike.")
describe("FFT_HP","Suppress slow components. Move the cutoff upward until drift fades. Stop if the broad pulse starts losing amplitude.")
describe("FFT_LP","Suppress rapid oscillations. Lower the cutoff to remove high-frequency noise. Watch for two closely spaced arrivals merging.")
describe("BUTTER_BP RADAR_BUTTER","Pass the central band with gradual roll-off. Compare low and high tones as the order increases. Narrow bands can lengthen the wavelet and obscure adjacent events.")
describe("BUTTER_LP","Attenuate frequencies above the cutoff with a smooth roll-off. Compare the high-frequency peak and the width of the main pulse.")
describe("BUTTER_HP","Reduce long-period drift while preserving faster oscillations. A steep response can produce oscillatory tails around sharp arrivals.")
describe("NOTCH","Reject a narrow interference band, such as a 50 Hz line. Locate the peak first. A wide notch also removes reflection energy at adjacent frequencies.")
describe("MEAN_TIME","Average nearby samples along time. This smooths random noise but broadens sharp pulses. Compare the isolated spike with the surrounding wavelet.")
describe("MEDIAN_TIME","Replace each sample with the local median. Isolated spikes disappear when most samples in the window are clean. Wide windows may flatten genuine peaks.")
describe("SONAR_MEAN","Average neighbouring native samples within each sonar ping. Missing spans remain gaps. A larger window reduces texture and can blur small acoustic targets.")
describe("SONAR_MEDIAN","Replace sonar counts by the median of neighbouring samples in each ping. Missing spans stay separate. Larger windows suppress isolated spikes but may remove narrow targets.")
describe("SPIKE RADAR_SPIKE","Estimate a prediction filter from trace autocorrelation and subtract predictable energy at a one-sample lag. Check wavelet compression against amplified noise. The result is sensitive to bandwidth.")
describe("PREDICT RADAR_PREDICT","Subtract a delayed linear prediction to suppress repeating energy. Start near the repetition period. Too short a lag can attenuate the primary reflection as well.")
describe("AGC RADAR_AGC","Scale a trace using local RMS energy. Compare weak late arrivals with the first pulse. Short windows can amplify background noise. Avoid interpreting the result as true relative reflectivity.")
describe("EXP","Apply a constant rate of gain in decibels with elapsed time. Use positive gain for decay compensation. Check whether late noise rises faster than reflections.")
describe("POWER","Use a time power law to compensate spreading. Increasing the exponent emphasizes late times relative to early times. Check the gain cap before comparing amplitudes.")
describe("NORMALIZE","Scale each trace toward a common RMS. Useful for acquisition stripes, but true lateral amplitude differences may disappear.")
describe("WINDOW_NORMALIZE","Scale each full trace using the RMS inside a selected time window. A finite gain cap limits noise amplification. Missing or zero-energy windows leave the trace unchanged. Relative lateral amplitudes are altered; compare against the original.")
describe("HORIZONTAL","Apply a gain trend from the start of the profile. Negative rates attenuate later stations. The example spans 200 m. Real profiles require continuous metric distance.")
describe("RADAR_LINEAR","Ramp amplitude linearly from unity to the chosen factor at the last sample. Compare the early and late pulses.")
describe("RADAR_EXP","Increase or decrease amplitude geometrically from unity to the final factor. For the same boost, this gives less gain midway than a linear ramp.")
describe("GAIN RADAR_MANUAL","Multiply all valid amplitudes by one factor. A factor of two doubles peaks and noise together. This changes scale without improving signal-to-noise ratio.")
describe("OFFSET","Add a constant to the trace. Move the baseline toward zero if a known bias affects the entire record. The zero-frequency peak changes.")
describe("STRIPE","Compare each trace RMS with a local median and limit the correction. Inspect the unusually bright and weak columns. True lateral contrasts can also be suppressed.")
describe("RUNNING STACK RADAR_MIX","Average adjacent traces at the same time. Coherent flat events survive random noise. Increasing the lateral span smears steep reflectors and narrow targets.")
describe("SUBTRACT","Subtract the local mean across traces. Highlight lateral changes while suppressing coherent horizontal bands. A narrow window may remove a gently dipping event.")
describe("BACKGROUND RADAR_BACKGROUND","Subtract the average background at each time across the section or radar segment. A flat arrival fades. A real horizontal interface can disappear with it.")
describe("DIFFERENCE","Subtract the previous trace. The first column becomes zero. Lateral changes stand out, while stationary reflections weaken and uncorrelated noise may increase.")
describe("AVG","Smooth first in time and then across traces. Change each window separately to see which direction loses detail.")
describe("MED RADAR_MEDIAN","Apply successive temporal and lateral medians. Useful for isolated outliers. Two one-dimensional passes can shift narrow peaks and differ from a single rectangular median.")
describe("DILATE","Take local signed maxima. Positive events spread and negative troughs shrink. Use for feature inspection only, since peak widths change.")
describe("ERODE","Take local signed minima. Negative events spread and positive peaks shrink. Compare the apparent width with the original before picking.")
describe("TAPER","Fade outer samples and traces with a cosine ramp. This softens boundary discontinuities before transforms and weakens real targets near the edges.")
describe("RMS_MUTE","Compare local RMS with neighbouring traces and zero sustained weak intervals. Inspect the central dropout. Zero is a processed value, distinct from missing data.")
describe("RMS_REPAIR","Identify sustained low RMS and estimate short gaps only when adjacent evidence meets the limits. The reconstructed interval is inferred. Keep the original for interpretation checks.")
describe("DROPOUT_MASK","Mark sustained exact zeros as missing when finite, nonzero samples exist on both sides. Check the central trace. A genuine zero interval may also qualify.")
describe("DROPOUT_REPAIR","Replace sustained zero runs by the average of the two adjacent traces only when their waveforms correlate sufficiently. Inferred samples may hide lateral discontinuities.")
describe("RADAR_WEAK","Compare trace RMS with the median positive RMS and mask unusually weak traces. Examine the weak vertical stripe. A quiet geological zone can resemble a faulty trace.")
describe("RADAR_PARTIAL","Mask every trace containing a gap in the original acquisition. Compare the shortened column with the full mask. This also hides its valid samples.")
describe("TOP","Suppress early arrivals above a picked boundary. The transition ends at the pick. Pick a different reference to move the boundary. The example uses synthetic horizons.")
describe("ABOVE","Retain samples below the selected horizon. Earlier energy fades toward zero above it. Missing picks leave the trace unchanged.")
describe("BELOW","Retain samples above a picked horizon or a fixed two-way time. Below the boundary, a direct cut or linear, cosine or exponential transition reduces the signal to zero. Missing picks leave those traces unchanged. This synthetic example illustrates a picked horizon.")
describe("BETWEEN","Keep the interval between two horizons. A crossed or missing pair leaves that trace unchanged. Widening the taper softens the boundaries.")
describe("BAND","Suppress a band centred on the selected reflection. Increase the half-width until the pulse fades. Adjacent arrivals inside the band also disappear.")
describe("KIRCHHOFF","Focus diffraction energy by summing along calculated travel paths with geometric weights. Compare the compactness of the synthetic 1500 m/s point target as velocity changes.")
describe("SIGNED_KIRCHHOFF","Focus SEG-Y traces on their common physical time grid using Kirchhoff migration. Negative times remain empty, as do unsupported samples. Choose an appropriate velocity and aperture; GPS gaps separate acquisition segments.")
describe("SIGNED_DIFFRACTION","Sum diffraction paths on the physical time grid of SEG-Y traces with variable delay. Times before zero remain empty. Choose velocity, aperture and navigation-gap limits for the survey.")
describe("DIFFRACTION","Sum neighbouring traces along travel-time curves using equal weights. Seek the most compact focus at the synthetic target velocity of 1500 m/s. Check edge artifacts.")
describe("GPR_MIGRATION","Focus ground radar diffractions with a common antenna separation, locally flat survey geometry and constant EM velocity. Use the measured system delay to convert instrument time to travel time. Compare the synthetic target at 0.168 m/ns.")
describe("GPR_KIRCHHOFF","Focus ground radar diffractions using a weighted Kirchhoff-type migration with phase shaping. Confirm velocity, time zero, antenna separation and locally flat geometry. Output amplitudes are normalized, not calibrated reflectivity. Compare the synthetic target at 0.168 m/ns.")
describe("EXPERIMENTAL","Experimental constant-velocity diffraction stack for zero offset. Inspect residual curvature on the synthetic 1500 m/s target. Validate the method on known geometry before interpretation.")
GUIDE.update(dict(zip(QC,(
    "Mask original traces with RMS at or below the limit. Compare the weak stripe with its neighbours.",
    "Mask original traces with RMS at or above the limit. Strong genuine reflections can also produce high RMS.",
    "Find traces reaching the specified absolute amplitude. A single extreme sample can flag the whole trace.",
    "Select traces similar to a reference using signed correlation. Reversed polarity reduces the match.",
    "Exclude one trace by its position. Its record ID is retained and all samples become missing."
))))
for radar_key, (seismic_key, _) in radar.SHARED_FILTERS.items():
    GUIDE[Op(radar_key)] = GUIDE[Op(seismic_key)]
for radar_key, (seismic_key, _) in radar.SHARED_GAINS.items():
    GUIDE[Op(radar_key)] = GUIDE[Op(seismic_key)]
for radar_key, seismic_key in radar.SHARED_SPATIAL.items():
    GUIDE[Op(radar_key)] = (GUIDE[Op(seismic_key)] +
                            " The operator works within uninterrupted groups of complete radar traces.")
GUIDE[Op.RADAR_SHARED_DISTANCE] = GUIDE[Op(HORIZONTAL)]
GUIDE[Op.REFERENCED_DISTANCE] = GUIDE[Op(HORIZONTAL)] + ' The named coordinate reference is stored with the processing layer.'
GUIDE[Op.RADAR_ENERGY_DECAY] = (
    "Apply a constant rate of gain in decibels per microsecond. "
    "Use positive gain to compensate decay and compare the late signal and noise. "
    "Time starts at the first stored sample; instrument origin and per-trace ReflexW delays "
    "are not applied. This is not a gain referenced to original physical travel time."
)
GUIDE[Op(radar.SHARED_GAIN)] += (
    " Radar time starts at the first stored sample; instrument origin and per-trace ReflexW "
    "delays are not applied. This is not a gain referenced to original physical travel time."
)


def explain(op,label):
    if op==Op.WINDOW_NORMALIZE and label in ('Start time (ms)','End time (ms)'):
        return 'This boundary selects the recorded time interval used to measure RMS; the resulting gain applies to the entire trace.'
    if label == "Maximum GPS gap (m)":
        return "Adjacent positions farther apart than this limit start a new segment; missing GPS remains blank."
    if label == "Window (samples)":
        return "Odd count of native ping samples; a larger window smooths more but can obscure small targets."
    if label.startswith("Distance CRS EPSG"):
        return "The recipe stores the effective track reference. Zero uses an existing calibrated distance axis."
    if label == "Edge (ns)":
        return "Sets the time width of the cosine taper at the start and end of each trace."
    if op==Op.RADAR_DEWOW:
        return "A longer estimate follows slower baseline variations. Very short windows remove the desired pulse."
    if label=="Value":
        return "Increase to raise the baseline. Negative values lower it." if op==Op.OFFSET else "Unity preserves amplitude. Zero removes it and negative values reverse polarity."
    if label.startswith("Cutoff"):
        return "Higher values retain more high-frequency energy." if op in (
            Op.FFT_LP,Op.BUTTER_LP,Op.RADAR_SHARED_FFT_LP,Op.RADAR_SHARED_BUTTER_LP
        ) else "Higher values reject more low-frequency energy."
    for prefix,description in EFFECTS:
        if label.startswith(prefix):return description
    raise KeyError(label)


EFFECTS = [
    (("Low frequency","Minimum frequency"),"Raise the lower edge to attenuate slow changes and broad arrivals."),
    (("High frequency","Maximum frequency"),"Lower the upper edge for less fine detail and less high-frequency noise."),
    ("Cosine transition width","Widen the ramps outside both radar passband edges for gentler transitions."),
    (("Cosine transition (%)","Cosine taper (%)"),"Set each inner ramp as a percentage of the band. Zero gives a sharp edge. Wider ramps reduce the flat passband."),
    ("Order","Increase for steeper roll-off and more potential ringing near abrupt changes."),
    ("Center frequency","Move the rejection band to the interference peak."),
    ("Notch bandwidth","Increase to reject a wider range around the centre."),
    ("Transition (%)","Soften the notch edges inside its bandwidth. The fully rejected interval narrows."),
    ("Trend window","A longer trend follows slower drift and preserves more low-frequency energy."),
    (("AGC window","Window (ns)") ,"Shorter windows respond to faster amplitude changes. Very short windows may enhance noise or alter peaks."),
    (("Window (ms)","Time window"),"Extend the vertical neighbourhood. Larger spans affect longer features and reduce temporal resolution."),
    (("Odd trace","Window (traces)"),"Extend the lateral neighbourhood. More traces increase mixing across dipping events."),
    ("Edge (ms)","Extend the fade from the first and last time samples."),
    ("Edge (traces)","Extend the fade inward from the left and right boundaries."),
    (("Maximum gain","Maximum relative gain"),"Limit amplification of weak energy. A larger cap may also boost noise."),
    (("Gain limit","Max. gain"),"Limit the boost in decibels. A 20 dB gain multiplies amplitude by ten."),
    ("Gain (dB / µs)", "Set the rate of amplitude change per microsecond. Negative rates attenuate."),
    ("Gain (dB","Increase the rate of amplitude growth every 100 ms. Negative rates attenuate."),
    ("Final gain","Set the multiplier reached at the last sample. One leaves the trace unchanged."),
    ("Gain factor","Scale every sample equally. Two doubles amplitude."),
    ("Time exponent","Increase the curvature of the gain function. Zero removes time dependence."),
    ("Reference time","Move the time scale of the gain curve. A longer reference reduces the boost."),
    ("Target RMS","Raise the desired trace RMS. The maximum gain can prevent reaching it."),
    ("Variation","Set the change in decibels per 100 m from the profile origin."),
    ("Operator","Use a longer prediction filter to model longer correlations. Too many coefficients can fit noise."),
    ("Diagonal loading","Regularize the predictor. Larger values stabilize the solution but reduce suppression."),
    ("Prediction lag","Move the prediction delay toward the spacing of repeat arrivals."),
    ("Threshold","Raise the fraction of median RMS to mask more weak traces."),
    ("RMS window","Average energy over more time to reduce sensitivity to individual samples."),
    ("Neighbours","Use more surrounding traces to estimate the local reference energy."),
    ("Relative threshold","Raise the fraction of neighbouring energy required to avoid a dropout flag."),
    (("Minimum duration","Minimum zero"),"Increase to protect short quiet intervals from detection."),
    ("Maximum gap","Allow longer lateral gaps to be repaired, increasing uncertainty."),
    (("Minimum signed","Minimum correlation"),"Raise toward one to require closer agreement between signed waveforms."),
    ("Maximum RMS","Increase the upper threshold to include more quiet traces."),
    ("Minimum RMS","Increase the lower threshold to keep only stronger outliers."),
    ("Absolute clipping","Lower the trigger to flag less extreme peaks of either polarity."),
    ("Trace position","Select a zero-based column. The example runs from 0 through 24."),
    ("Destination","Choose the reference that ends the early-time mute. The example uses shallow and deep picks."),
    ("Lower horizon","Choose a deeper boundary. The illustration uses a synthetic lower reflector."),
    ("Half-width","Set the suppressed duration on each side of the pick."),
    (("Transition width","Cosine taper (ms)"),"Lengthen the fade between retained and suppressed energy. Zero makes an abrupt cut."),
    ("Transition","Choose a constant slope, a slow exponential rise or a smooth cosine ramp."),
    ("Velocity","Change the travel-time curvature. Too low or high a velocity leaves the event unfocused."),
    ("EM velocity","Enter electromagnetic wave velocity in m/ns. Adjust it to match measured diffraction curvature."),
    ("System delay","Subtract this instrumental delay from recorded two-way time before calculating paths."),
    ("Antenna separation","Enter the measured transmitter–receiver separation in metres along the profile."),
    ("Geographic EPSG","Record the horizontal reference used to calculate geodesic trace distances from longitude and latitude. Use zero for the native reference."),
    ("Half-aperture","Increase how far each side contributes. A large span may admit unrelated events."),
    ("Max station","Split the line across larger jumps. The example includes a 3 m station gap."),
    ("Model","Use zero offset, absolute travel time or time relative to the direct arrival."),
    ("Offset","Supply source-to-receiver separation for nonzero-offset models."),
    ("Angle","Use a depth-dependent opening angle. Zero uses a fixed aperture."),
    ("Anti-alias","Average over steep travel-time slopes to reduce sampling artifacts at some cost in detail."),
    ("Nominal spacing","Set a uniform station step in metres. Zero uses measured distances.")
]
