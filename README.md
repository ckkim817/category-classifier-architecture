# Category Classifier Architecture

500만 개 이커머스 상품을 10,000개 계층형 카테고리에 자동 분류하는 멀티모달 모델 아키텍처, 프로덕션 파이프라인(1억 원 1회 전수 예산 내), 단계별 배포 및 지속 고도화 로드맵 설계 저장소입니다.

## 바로 보기

- **인터랙티브 프레젠테이션 (GitHub Pages)**: https://ckkim817.github.io/category-classifier-architecture/ (프레젠테이션 빌드 반영 시 자동 게시)
- **최종 통합 마스터 설계서**: [docs/category-classifier-master-design.md](docs/category-classifier-master-design.md)

## 문서 구성

- [docs/category-classifier-master-design.md](docs/category-classifier-master-design.md): 1-1 아키텍처와 1-2 로드맵 최종 통합본 (Mermaid 다이어그램 포함)
- [docs/1-1-model-architecture.md](docs/1-1-model-architecture.md): `T0`~`T5` 독립 이중 판독 캐스케이드, 모델 선정 및 비교 실측
- [docs/1-1-production-pipeline-cost.md](docs/1-1-production-pipeline-cost.md): 대규모 백필 및 온라인 서빙 파이프라인, 장애 복구, 1억 원 예산 실증
- [docs/1-2-evolution-deployment-roadmap.md](docs/1-2-evolution-deployment-roadmap.md): Shadow/Canary 단계별 배포, 현장 피드백 재학습, 조건부 증류 및 택소노미 개편 대응
- `docs/contracts/`: 설계 수치와 계산식의 단일 정본 JSON (`cc1`, `cc2`, `cc3`)

## 재현 및 자동 검증

모든 설계 수치, 예산 계산, 문서 간 교차 일관성은 Python 표준 라이브러리만으로 재현 검증할 수 있습니다(Python 3.9+ 지원, 외부 패키지 불필요).

```bash
# 전체 문서 및 계약 교차 일관성 감사 (18개 항목)
python3 scripts/verify_master_consistency.py

# 전체 단위 테스트 및 실패 주입 테스트 (319개)
python3 -m unittest discover -s tests
```
