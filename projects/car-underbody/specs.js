// 차종·세대별 구조: '동력 | 변속기 | 구동 | 앞 서스펜션 | 뒤 서스펜션 | 특징'
// 동력: 'I4 1.6T g'(직렬 4기통 1.6 터보 가솔린, d 디젤, TT 트윈터보) 또는 'EV 84 32 rear'(kWh, 모듈 수, 모터 위치)
// 변속기: AT8 자동, DCT7 듀얼 클러치, CVT, HEV 하이브리드. 구동: FF FR AWD(가로 엔진) 4WD(세로 엔진), 뒤에 +F면 사다리꼴 프레임
// 앞: S 맥퍼슨 스트럿, DW 윗팔이 있는 방식. 뒤: TB 토션빔, ML 멀티링크, 5L 일체식+코일, LEAF 일체식+판스프링, ST 스트럿
// 특징: slide 양쪽 미닫이문, ray 조수석 쪽 가운데 기둥 없음, cast 뒤 차체 일체 주조, tleaf 가로 판스프링, air 에어 서스펜션, est 모듈 수 추정
// 여러 사양 중 대표 하나 (2026-12-28 조사). est는 모듈 수 추정. 티볼리 변속기, 그랑 콜레오스 서스펜션, G90·스타리아 앞 서스펜션 등은 확인하지 못한 값
window.CAR_SPEC = {
  '캐스퍼': { AX1: 'I3 1.0 g|AT4|FF|S|TB', '일렉트릭 (AX1 EV)': 'EV 49 0 front|||S|TB|est' },
  '아반떼': { CN7: 'I4 1.6 g|CVT|FF|S|TB', AD: 'I4 1.6 g|AT6|FF|S|TB', MD: 'I4 1.6 g|AT6|FF|S|TB' },
  '쏘나타': { '*': 'I4 1.6T g|AT8|FF|S|ML', DN8: 'I4 2.0 g|AT6|FF|S|ML', LF: 'I4 2.0 g|AT6|FF|S|ML', YF: 'I4 2.0 g|AT6|FF|S|ML' },
  '그랜저': { GN7: 'I4 2.5 g|AT8|FF|S|ML', IG: 'V6 3.0 g|AT8|FF|S|ML', HG: 'V6 3.0 g|AT6|FF|S|ML' },
  '코나': { SX2: 'I4 1.6T g|AT8|FF|S|TB', OS: 'I4 1.6T g|DCT7|FF|S|TB' },
  '투싼': { NX4: 'I4 1.6T g|DCT7|FF|S|ML', TL: 'I4 1.6T g|DCT7|FF|S|ML', 'LM (ix35)': 'I4 2.0T d|AT6|FF|S|ML' },
  '싼타페': { MX5: 'I4 2.5T g|DCT8|FF|S|ML', TM: 'I4 2.2T d|AT8|FF|S|ML', DM: 'I4 2.2T d|AT6|FF|S|ML' },
  '팰리세이드': { LX3: 'I4 2.5T g|AT8|FF|S|ML', LX2: 'V6 3.8 g|AT8|FF|S|ML' },
  '아이오닉 5': { '*': 'EV 84 32 rear|||S|ML' }, '아이오닉 6': { '*': 'EV 84 32 rear|||S|ML' }, '아이오닉 9': { '*': 'EV 110.3 42 rear|||S|ML|est' },
  '스타리아': { US4: 'I4 2.2T d|AT8|FF|S|ML|slide', '그랜드 스타렉스': 'I4 2.5T d|AT5|FR|S|5L|slide' },
  '모닝': { '*': 'I3 1.0 g|AT4|FF|S|TB' }, '레이': { '*': 'I3 1.0 g|AT4|FF|S|TB|ray' },
  'K5': { DL3: 'I4 1.6T g|AT8|FF|S|ML', JF: 'I4 2.0 g|AT6|FF|S|ML', TF: 'I4 2.0 g|AT6|FF|S|ML' },
  'K8': { GL3: 'V6 3.5 g|AT8|FF|S|ML', 'K7 (YG)': 'V6 3.0 g|AT8|FF|S|ML' },
  '셀토스': { '*': 'I4 1.6T g|AT8|FF|S|TB' },
  '스포티지': { NQ5: 'I4 1.6T g|DCT7|FF|S|ML', QL: 'I4 2.0T d|AT8|FF|S|ML', SL: 'I4 2.0T d|AT6|FF|S|ML' },
  '쏘렌토': { MQ4: 'I4 2.5T g|DCT8|FF|S|ML', UM: 'I4 2.2T d|AT8|FF|S|ML', XM: 'I4 2.2T d|AT6|FF|S|ML' },
  '카니발': { KA4: 'V6 3.5 g|AT8|FF|S|ML|slide', YP: 'I4 2.2T d|AT8|FF|S|ML|slide', VQ: 'I4 2.9T d|AT5|FF|S|ML|slide' },
  'EV3': { '*': 'EV 81.4 0 front|||S|ML|est' }, 'EV6': { '*': 'EV 84 32 rear|||S|ML|est' }, 'EV9': { '*': 'EV 99.8 38 rear|||S|ML' },
  '타스만': { '*': 'I4 2.5T g|AT8|4WD+F|DW|LEAF' },
  'G70': { '*': 'I4 2.5T g|AT8|FR|S|ML' }, 'G80': { RG3: 'I4 2.5T g|AT8|FR|DW|ML', DH: 'V6 3.3 g|AT8|FR|DW|ML' },
  'G90': { RS4: 'V6 3.5TT g|AT8|FR|DW|ML|air', HI: 'V6 3.8 g|AT8|FR|DW|ML' },
  'GV60': { '*': 'EV 84 32 rear|||S|ML|est' }, 'GV70': { '*': 'I4 2.5T g|AT8|FR|S|ML' }, 'GV80': { '*': 'I4 2.5T g|AT8|FR|DW|ML' },
  '티볼리': { '*': 'I4 1.5T g|AT6|FF|S|TB' }, '액티언': { '*': 'I4 1.5T g|AT8|FF|S|ML' }, '토레스': { '*': 'I4 1.5T g|AT8|FF|S|ML' },
  '렉스턴': { 'Y400 (G4 렉스턴)': 'I4 2.2T d|AT7|4WD+F|DW|ML', Y200: 'I5 2.7T d|AT5|4WD+F|DW|5L' }, '렉스턴 스포츠': { '*': 'I4 2.2T d|AT6|4WD+F|DW|5L' },
  '아르카나': { '*': 'I4 1.6 g|CVT|FF|S|TB' }, '그랑 콜레오스': { '*': 'I4 1.5T g|HEV|FF|S|ML|hev' },
  '트랙스 크로스오버': { '*': 'I3 1.2T g|AT6|FF|S|TB', '트랙스 (1세대)': 'I4 1.4T g|AT6|FF|S|TB' }, '트레일블레이저': { '*': 'I3 1.35T g|CVT|FF|S|TB' },
  '5시리즈': { G60: 'I4 2.0T g|AT8|FR|DW|ML', G30: 'I4 2.0T g|AT8|FR|DW|ML', F10: 'I6 3.0T g|AT8|FR|DW|ML' },
  'X5': { G05: 'I6 3.0T g|AT8|4WD|DW|ML', F15: 'I6 3.0T d|AT8|4WD|DW|ML' },
  'E-클래스': { W214: 'I4 2.0T g|AT9|FR|DW|ML', W213: 'I4 2.0T g|AT9|FR|DW|ML', W212: 'V6 3.5 g|AT7|FR|S|ML' },
  'GLC': { '*': 'I4 2.0T g|AT9|4WD|DW|ML' },
  '모델 3': { '*': 'EV 60 4 rear|||DW|ML' }, '모델 Y': { '*': 'EV 60 4 rear|||DW|ML|cast,est' },
  'XC60': { '2세대': 'I4 2.0T g|AT8|AWD|DW|ML|tleaf', '1세대': 'I5 2.4T d|AT6|AWD|S|ML' },
  'ES': { 'XV70 (7세대)': 'I4 2.5 g|HEV|FF|S|ML|hev', 'XV60 (6세대)': 'I4 2.5 g|HEV|FF|S|ST|hev' },
};
