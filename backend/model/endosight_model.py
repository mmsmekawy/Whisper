
import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision
from torchvision.models.resnet import ResNet, BasicBlock

RESNET30_LAYERS = [2, 3, 6, 3]


def make_resnet30(num_classes=1000):
    return ResNet(
        BasicBlock,
        RESNET30_LAYERS,
        num_classes=num_classes
    )


class ResNet30Encoder(nn.Module):
    def __init__(self, pretrained=False):
        super().__init__()

        net = make_resnet30()
        self.init_info = "random initialization"

        # Match the trained architecture. The checkpoint supplies the weights.
        if pretrained:
            ref = torchvision.models.resnet34(
                weights=torchvision.models.ResNet34_Weights.IMAGENET1K_V1
            ).state_dict()

            own = net.state_dict()
            compatible = {
                k: v for k, v in ref.items()
                if k in own
                and own[k].shape == v.shape
                and not k.startswith("fc.")
            }
            net.load_state_dict(compatible, strict=False)
            self.init_info = "partial ImageNet initialization"

        self.conv1 = net.conv1
        self.bn1 = net.bn1
        self.relu = net.relu
        self.maxpool = net.maxpool

        self.layer1 = net.layer1
        self.layer2 = net.layer2
        self.layer3 = net.layer3
        self.layer4 = net.layer4

    def forward(self, x):
        x0 = self.relu(self.bn1(self.conv1(x)))
        x1 = self.layer1(self.maxpool(x0))
        x2 = self.layer2(x1)
        x3 = self.layer3(x2)
        x4 = self.layer4(x3)

        return x0, x1, x2, x3, x4


def cbr(in_channels, out_channels):
    return nn.Sequential(
        nn.Conv2d(
            in_channels, out_channels,
            kernel_size=3, padding=1, bias=False
        ),
        nn.BatchNorm2d(out_channels),
        nn.ReLU(inplace=True)
    )


class UpBlock(nn.Module):
    def __init__(self, cin, cskip, cout, drop=0.0):
        super().__init__()

        self.conv = nn.Sequential(
            cbr(cin + cskip, cout),
            nn.Dropout2d(drop) if drop > 0 else nn.Identity(),
            cbr(cout, cout)
        )

    def forward(self, x, skip):
        x = F.interpolate(
            x,
            size=skip.shape[-2:],
            mode="bilinear",
            align_corners=False
        )
        return self.conv(torch.cat([x, skip], dim=1))


class EndoSight(nn.Module):
    def __init__(self, pretrained=False):
        super().__init__()

        self.encoder = ResNet30Encoder(pretrained)

        self.up4 = UpBlock(512, 256, 256, 0.1)
        self.up3 = UpBlock(256, 128, 128, 0.1)
        self.up2 = UpBlock(128, 64, 64)
        self.up1 = UpBlock(64, 64, 32)

        self.final = nn.Sequential(
            cbr(32, 16),
            nn.Conv2d(16, 1, 1)
        )

        nn.init.constant_(self.final[-1].bias, -4.0)

        self.cls_head = nn.Sequential(
            nn.Dropout(0.2),
            nn.Linear(1024, 1)
        )

    def forward(self, x):
        x0, x1, x2, x3, x4 = self.encoder(x)

        d = self.up4(x4, x3)
        d = self.up3(d, x2)
        d = self.up2(d, x1)
        d = self.up1(d, x0)

        d = F.interpolate(
            d,
            size=x.shape[-2:],
            mode="bilinear",
            align_corners=False
        )

        seg = self.final(d)

        pooled = torch.cat([
            F.adaptive_avg_pool2d(x4, 1).flatten(1),
            F.adaptive_max_pool2d(x4, 1).flatten(1)
        ], dim=1)

        cls = self.cls_head(pooled)

        return seg, cls
