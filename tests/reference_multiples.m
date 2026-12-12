rng(38);dt=.125;nt=64;ns=1601;ids=(1:nt)';ids(37:end)=ids(37:end)+19;
p=30+.03125*(1:nt)';t=(0:ns-1)'*dt;
A=.1*randn(ns,nt);
for k=2:4
  A=A+2*exp(-((t-k*p'-.15)/.35).^2);
end
A(520,14)=NaN;p(5:6)=NaN;A=single(A);
theory=seismicMultipleTheory252(p,dt,ns);
hits=detectSeismicMultiples252(A,p,dt,ids,.5,@(~,~)[]);
assert(nnz(isfinite(hits))>100);
save('multiples.mat','theory','hits','A','p','dt','ids','-v7');
