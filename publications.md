# HOW TO ADD A PUBLICATION
# Copy the block below, remove the # from each line, and fill in your details.
# Lines starting with # do NOT appear on the website. Newest year is shown first.
# Only title is required — leave out any line you don't have.
#
# - title: "Your Paper Title Here"
#   authors: "Abhishek Singh Chauhan, Co-Author Name, Supervisor Name"
#   venue: "Medical Image Computing and Computer Assisted Intervention (MICCAI)"
#   year: 2026
#   type: "conference"                       (conference, journal, preprint or workshop)
#   award: "Oral"                            (shown as a small badge, e.g. Oral, Spotlight, Best Paper)
#   highlight: true                          (gives the paper a soft highlight)
#   image: "assets/papers/my-paper.png"      (thumbnail — upload the image to assets/papers/)
#   tldr: "One sentence on what the paper shows."
#   pdf: "https://link-to-pdf"
#   arxiv: "https://arxiv.org/abs/xxxx.xxxxx"
#   code: "https://github.com/aschauhan5d/repo"
#   project: "https://project-page"
#   doi: "https://doi.org/xxxxx"
#
# A BibTeX entry is made automatically. To use your own instead, add:
#   bibtex: |
#     @inproceedings{chauhan2026title,
#       title = {...},
#       ...
#     }


- title: "DualGateNet: Explainable Pneumo 16 L Hybrid SE-ResNet50 and Vision Transformer Learnable Fusion"
  authors: "Abhishek Singh Chauhan, Varsha Mittal"
  venue: "IEEE CHANDICON, Chandigarh, India"
  abbr: "CHANDICON"
  year: 2026
  type: "conference"
  doi: "https://doi.org/10.1109/CHANDICON70877.2026.11767777"
  abstract: "Automated pneumonia detection from chest radiographs (CXRs) is clinically critical yet challenging. CNNs capture local texture patterns effectively while Vision Transformers (ViTs) model global dependencies; neither alone provides the complementary insight needed for reliable clinical deployment. We present DualGateNet, a dual-branch architecture fusing an SE-ResNet50 CNN branch with a ViT-B/16 branch via a learnable softmax fusion gate (α, β), α + β = 1, learned entirely from data. Explainability is delivered through a dual-stream XAI pipeline: Grad-CAM++ on the CNN branch and Attention Rollout on the ViT branch. A novel Cross-Branch Consistency Loss (λ = 0.1) aligns both saliency streams spatially during training. On the Kermany dataset (5,856 images), DualGateNet achieves 87.98% accuracy and AUC-ROC 0.9673 (weighted F1 0.8745), outperforming all CNN-only baselines on AUC (ResNet50 0.9330, DenseNet121 0.9414, EfficientNetB0 0.9428) and standalone ViT-B/16 (0.9592). The learned gate converges to α_CNN = 0.5399, β_ViT = 0.4601. At Youden's J threshold (0.9722), accuracy reaches 93.27% with sensitivity 0.9718 and specificity 0.8675."
  bibtex: |
    @inproceedings{chauhan2026dualgatenet,
      title     = {DualGateNet: Explainable Pneumo 16 L Hybrid SE-ResNet50 and Vision Transformer Learnable Fusion},
      author    = {Chauhan, Abhishek Singh and Mittal, Varsha},
      booktitle = {2026 IEEE Chandigarh Subsection International Conference (CHANDICON)},
      address   = {Chandigarh, India},
      year      = {2026},
      doi       = {10.1109/CHANDICON70877.2026.11767777}
    }
