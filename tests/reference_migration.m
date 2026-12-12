% Run from a scratch folder with SonarDZPRO v3.122 on the MATLAB path.
% Provide samples.mat with samples (at least 512 x 48 non-private or authorized samples).
migrationTest313();
load('samples.mat','samples')
A=single(samples(1:512,1:48));
A(53:77,3)=NaN; A(:,11)=NaN;
dt=1/8000; x=(0:47)'*.5; x(5)=x(4);x(10)=4.3;
seg=[ones(22,1);0;2*ones(23,1);3;3];
out=struct();
for k=0:5
 p=migrationDefaults313(1480);p.maxTraces=0;p.method=mod(k,2);p.aperture=5;
 p.model=floor(k/2);p.offset=2;
 p.adaptive353=k>=2;p.maxAngle353=35;p.antiAlias353=k>=4;
 if k==5,p.targetVelocity354=(1461:1508)';end
 out.(['case' num2str(k)])=migrationCore313(A,dt,x,seg,p,@(~,~)[]);
end
save('reference.mat','A','dt','x','seg','out','-v7');
seismicHyperbolaTest345();
diffractionSeparationTest355();
sideReflectionTest358();
load('samples.mat','samples')
A=single(samples(1:512,1:48));dt=.000125;x=(0:47)'*.5;
samples=A;
D=seismicDiffractionStackExperimental(A,8000,x,1480,5,0);
seg=ones(48,1);seg(24:end)=2;A(66:90,5)=NaN;
p=struct('roi',[2 44],'twt',[5 55],'radius',3,'maxSlope',1,'nSlopes',5,'windowMs',2,'threshold',.8,'strength',.85,'gap',10);
[B,R,S,M,st]=diffSeparate355(A,dt,x,seg,p,@(~,~)[]);
save('extra.mat','D','A','samples','B','R','S','M','st','-v7')
