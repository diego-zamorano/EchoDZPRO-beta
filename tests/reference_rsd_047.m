function reference_rsd_047(directory, output)
% Requires the frozen indexRSD and planAmp functions on the MATLAB path.
files=dir(fullfile(directory,'*.RSD'));
assert(~isempty(files));
for f=files'
    [bytes,R,~,unknown]=indexRSD(fullfile(f.folder,f.name),@disp);
    assert(unknown==0);
    groups=unique(R(:,2:3),'rows');
    hashes=zeros(size(groups,1),32,'uint8');
    for k=1:size(groups,1)
        digest=java.security.MessageDigest.getInstance('SHA-256');
        for j=find(all(R(:,2:3)==groups(k,:),2))'
            counts=uint16(planAmp(bytes,R(j,:)));
            digest.update(typecast(counts(:),'int8'));
        end
        hashes(k,:)=reshape(typecast(digest.digest(),'uint8'),1,[]);
    end
    save(fullfile(output,[f.name '.mat']),'R','unknown','groups','hashes','-v7');
    disp([f.name ' complete']);
    clear bytes
end
end
