% Compare horizon shapes and the local RMS detector to SonarDZPRO 3.122.
% Supply samples.mat locally (at least 512 samples x 48 traces at 8 kHz).
load('samples.mat','samples');
A=single(samples(1:512,1:48));
item.originalData.samples=A;item.dtMs=.125;item.sampleRate=8000;
bottom=10+(1:48)*.05;bottom(7)=NaN;item.originalPicking=bottom;
out=struct();
for name={'linear','cosine','exponential'}
 p=struct('shape',name{1},'widthMs',5);
 item.layers=struct('name','Top Mute','type','top_mute','enabled',true,'params',p);
 out.(name{1})=processSeismicChain217(item);
end
rng(39);
x=single(repmat(randn(512,1),1,48)+.01*randn(512,48));
x(61:118,11)=0;x(150:300,23:24)=x(150:300,23:24)*.01;
x(340:400,:)=0;
p=struct('mode','mask','windowMs',1,'neighbors',4,'thresholdPct',12,'minMs',2,'maxGap',2,'minCorrelation',.8);
[muted,bad]=traceDropout271(x,1:48,x,.125,p);
p.mode='interpolate';
[fixed,~,repaired]=traceDropout271(x,1:48,x,.125,p);
assert(nnz(bad)>0 && nnz(repaired)>0);
save('quality.mat','A','bottom','out','x','bad','muted','fixed','repaired','-v7');
