"""Realistic preset workflows. Each preset is a dict of technique intensities."""
PRESETS = {
    "old_legal": {
        "label": "Old Legal Document",
        "description": "Yellowed, textured paper with foxing, faint stains and slight uneven lighting.",
        "params": {"paper_texture": .55, "aging": .6, "stains": .3, "faded_ink": .2, "uneven_light": .3, "shadow": .15,
                   "rotation": 1.2, "dust": .25, "gaussian_noise": .12, "contrast": .15},
    },
    "poor_photocopy": {
        "label": "Poor Quality Photocopy",
        "description": "Toner streaks, hard thresholding, dark copier margins and speckles.",
        "params": {"photocopy": .75, "dust": .4, "salt_pepper": .15, "rotation": -1.8, "skew": .2, "faded_ink": .2, "contrast": .1},
    },
    "low_quality_scanner": {
        "label": "Low-Quality Scanner",
        "description": "Skew, motion blur, sensor noise, low contrast and a scanner-lid shadow.",
        "params": {"rotation": 2.0, "skew": .2, "perspective": .2, "motion_blur": .12, "gaussian_noise": .22,
                   "contrast": .22, "brightness": -.1, "shadow": .3, "gaussian_blur": .1},
    },
    "faded_historical": {
        "label": "Faded Historical Agreement",
        "description": "Heavily faded ink on aged paper with low contrast and blotchy lighting.",
        "params": {"faded_ink": .45, "aging": .7, "paper_texture": .5, "contrast": .2, "uneven_light": .3, "stains": .2,
                   "gaussian_noise": .08},
    },
    "damaged_paper": {
        "label": "Damaged Paper Document",
        "description": "Stains, warping, perspective distortion, shadows, dust and noise combined.",
        "params": {"stains": .8, "warp": .55, "perspective": .4, "shadow": .5, "dust": .6, "aging": .5, "paper_texture": .5,
                   "salt_pepper": .1, "rotation": -3.0, "faded_ink": .3, "gaussian_blur": .15},
    },
}
