# Benchmark

Thư mục này chỉ phục vụ đánh giá hệ thống RAG.

## Chạy Benchmark

```bash
cd benchmark/benchmark/benchmark_process
python run_all.py
```

Các script chính:

- `benchmark_process/eval_retrieval.py`: đo Hit Rate@3 cho retrieval.
- `benchmark_process/eval_matching.py`: đo ROUGE-L và BERTScore.
- `benchmark_process/visualize.py`: xuất biểu đồ từ kết quả.
- `benchmark_data_preprocessing/`: chuẩn hóa dữ liệu benchmark đầu vào.

Benchmark đọc cấu hình Neo4j và embedding từ `chatbot/.env`, nhưng không chứa runtime API.
