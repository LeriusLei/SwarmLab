# Attribution and scope

The Swarmlab source is distributed under the repository's [GNU GPL version 3](LICENSE). The following materials retain their respective terms.

## Multi-agent traces

The nine MAST examples derive from Mert Cemri et al., [Why Do Multi-Agent LLM Systems Fail?](https://proceedings.neurips.cc/paper_files/paper/2025/hash/b1041e52d3be19f0a9bc491657488e4a-Abstract-Datasets_and_Benchmarks_Track.html), [MAST-Data](https://huggingface.co/datasets/mcemri/MAST-Data), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [source manifest](datasets/mast-sources.json) identifies the original files and revisions. Swarmlab selected nine logs, projected structural fields, discarded conversation content and embedded the resulting metadata and derived summaries in the reader. The same attribution applies to those projections. No endorsement is implied.

## Job-shop benchmarks

The frozen experiments used the [JSPLIB](https://github.com/tamy0612/JSPLIB) benchmark facts FT06 and FT10 (Fisher & Thompson), LA16 (Lawrence) and ABZ5 (Adams, Balas & Zawack). Source blob identifiers are retained in [jobshop.json](datasets/jobshop.json). The machine sequences, operation durations and optimum values were also verified against [JobShopLib](https://github.com/Pabloo22/job_shop_lib/blob/main/job_shop_lib/benchmarking/benchmark_instances.json), Git blob `59fed2293b9fbf67e56f89087f7a5a2aeaa1d559`. The four numerical instances match exactly. JobShopLib's notice follows.

MIT License

Copyright (c) 2024 Pablo Ariño

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
