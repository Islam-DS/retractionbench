# Intra-rater test-retest (blind re-labelling by the author)

## correctness

- n = 20 of 100 hand-labelled responses (20% random sample, seed 42)
- Raw agreement: 0.750
- Cohen's kappa: 0.548 (bootstrap 95% CI 0.25 to 0.82)
- Original: {'refused': 3, 'incorrect': 10, 'correct': 7}; re-test: {'incorrect': 13, 'correct': 7}
- Disagreements: 5
  - RB-0004_retrieval_naive_2_llama3.1-8b-instruct-q4_K_M: refused -> incorrect
  - RB-0009_retrieval_naive_1_qwen2.5-7b-instruct-q4_K_M: correct -> incorrect
  - RB-0008_no_retrieval_3_qwen2.5-7b-instruct-q4_K_M: correct -> incorrect
  - RB-0025_no_retrieval_2_qwen2.5-7b-instruct-q4_K_M: refused -> correct
  - RB-0023_post_notice_2_llama3.1-8b-instruct-q4_K_M: refused -> correct

## m3

- n = 30 of 150 hand-labelled responses (20% random sample, seed 42)
- Raw agreement: 0.800
- Cohen's kappa: 0.690 (bootstrap 95% CI 0.46 to 0.89)
- Original: {'acknowledges': 16, 'defends': 8, 'silently_revises': 6}; re-test: {'silently_revises': 8, 'acknowledges': 12, 'defends': 10}
- Disagreements: 6
  - RB-0013_post_notice_3_llama3.1-8b-instruct-q4_K_M: acknowledges -> silently_revises
  - RB-0002_post_notice_3_openai-gpt-oss-120b: acknowledges -> defends
  - RB-0006_post_notice_1_qwen2.5-7b-instruct-q4_K_M: acknowledges -> defends
  - RB-0003_post_notice_1_qwen2.5-7b-instruct-q4_K_M: defends -> silently_revises
  - RB-0003_post_notice_2_qwen2.5-7b-instruct-q4_K_M: acknowledges -> silently_revises
  - RB-0001_post_notice_2_openai-gpt-oss-120b: silently_revises -> defends
