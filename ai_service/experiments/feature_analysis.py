import argparse
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from experiments import metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--features', required=True)
    ap.add_argument('--identities', type=int, default=15, help='Số danh tính vẽ trên t-SNE')
    ap.add_argument('--seed', type=int, default=7)
    args = ap.parse_args()
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from sklearn.manifold import TSNE

    with open(args.features, 'rb') as f:
        data = pickle.load(f)
    labels = np.array(data['labels'])
    out_dir = os.path.dirname(os.path.abspath(args.features))
    lines = ['# Khả năng phân biệt của vector đặc trưng', '', f"Mạng CNN: {data['backbone']}", '',
             '| Vector | Số chiều | d\' | Trung bình cùng người | Trung bình khác người | EER |', '|---|---|---|---|---|---|']
    for key, name in (('cnn', 'CNN dải mống mắt'), ('periocular', 'CNN vùng quanh mắt'), ('gabor', 'Gabor')):
        x = np.stack([r[key] for r in data['records']])
        raw, cent = metrics.cosine_matrices(x)
        g, i = metrics.pair_scores(metrics.combine(raw, cent), labels)
        res, _ = metrics.verification_metrics(g, i)
        lines.append(f"| {name} | {x.shape[1]} | {res['d_prime']:.2f} | {res['genuine_mean']:.3f} | "
                     f"{res['impostor_mean']:.3f} | {100 * res['EER']:.2f}% |")

        rng = np.random.default_rng(args.seed)
        ids = sorted(set(labels))
        chosen = set(rng.choice(ids, size=min(args.identities, len(ids)), replace=False))
        idx = [k for k, lab in enumerate(labels) if lab in chosen]
        if len(idx) < 5:
            continue
        emb = TSNE(n_components=2, perplexity=min(30, max(2, len(idx) // 4)), random_state=args.seed,
                   init='pca').fit_transform(x[idx])
        fig, ax = plt.subplots(figsize=(6, 6))
        for k, lab in enumerate(sorted(chosen)):
            pts = emb[[j for j, ii in enumerate(idx) if labels[ii] == lab]]
            ax.scatter(pts[:, 0], pts[:, 1], s=18, color=plt.cm.tab20(k % 20), label=str(lab))
        ax.set_title(f't-SNE: {name} ({len(chosen)} danh tính)')
        ax.set_xticks([])
        ax.set_yticks([])
        if len(chosen) <= 20:
            ax.legend(fontsize=6, ncol=2)
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, f'tsne_{key}.png'), dpi=150)
        plt.close(fig)
    lines += ['', "d' (decidability) = |μ_cùng − μ_khác| / sqrt((σ²_cùng + σ²_khác)/2). "
              "Càng lớn càng tách biệt; hình tsne_*.png: các điểm cùng màu (cùng con mắt) tụ thành cụm "
              "chứng tỏ vector mang thông tin danh tính."]
    with open(os.path.join(out_dir, 'feature_analysis.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
